#!/usr/bin/env python3
# Harness: tool dispatch -- expanding what the model can reach.
"""
s02_tool_use.py - Tools

The agent loop from s01 didn't change. We just added tools to the array
and a dispatch map to route calls.

    +----------+      +-------+      +------------------+
    |   User   | ---> |  LLM  | ---> | Tool Dispatch    |
    |  prompt  |      |       |      | {                |
    +----------+      +---+---+      |   bash: run_bash |
                          ^          |   read: run_read |
                          |          |   write: run_wr  |
                          +----------+   edit: run_edit |
                          tool_result| }                |
                                     +------------------+

Key insight: "The loop didn't change at all. I just added tools."
"""


# 相较于s01有以下的变化
# 添加几个tools
# 沙箱路径(让agent只能够在允许的路径下面工作)


import os
import subprocess
from pathlib import Path
# 处理文件路径的库

try:
    import readline
    readline.parse_and_bind('set bind-tty-special-chars off')
    # 关闭终端字符的自动绑定,例如终端中某些字符可能自动绑定删除
except ImportError:
    pass

from anthropic import Anthropic
from dotenv import load_dotenv
from openai import OpenAI
load_dotenv(override=True)
# override在s01也出现过,表示.env文件里面的内容的优先级比环境变量的优先级更高

# if os.getenv("ANTHROPIC_BASE_URL"):
    # os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)


WORKDIR = Path.cwd()
# 获取当前程序的工作路径,为后面的路径沙箱做准备
client = OpenAI(base_url=os.getenv("ANTHROPIC_BASE_URL"))
MODEL = os.environ["MODEL_ID"]
# 创建客户端sdk

SYSTEM = f"You are a coding agent at {WORKDIR}. Use tools to solve tasks. Act, don't explain."
# 系统提示词


# 定义路径沙箱函数
def safe_path(p: str) -> Path:
    # 返回path类型文件
    path = (WORKDIR / p).resolve()
    # 传入函数的p路径和上面定义的WORKDIR做一个拼接
    # .resolve方法是将上面的路径转化为绝对路径

    if not path.is_relative_to(WORKDIR):
        # path.is_relative_to()方法是path是否在后面路径中或者是否等于后面的路径
        # 这一行就是判断path路径是否等于WORKDIR或者path路径是否在WORKDIR路径之下,返回bool值
        raise ValueError(f"Path escapes workspace: {p}")
        # 超出路径就抛出异常
        # raise是主动抛出异常
    return path
    # 返回绝对路径



# 同s01一样定义工具run_bash
def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command blocked"
    try:
        r = subprocess.run(command, shell=True, cwd=WORKDIR,
                           capture_output=True, text=True, errors="replace",
                           timeout=120)
        out = (r.stdout + r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Timeout (120s)"



def run_read(path: str, limit: int = None) -> str:
    # 定义读文件工具,limit参数:限制返回行数
    try:
        text = safe_path(path).read_text(encoding="utf-8")
        # safe_path函数返回对象是一个path对象,使用read_text方法读取文件,编码格式是utf-8
        lines = text.splitlines()
        # 按照行拆分
        if limit and limit < len(lines):
            # 如果limit参数发力,就会截断数据
            lines = lines[:limit] + [f"... ({len(lines) - limit} more lines)"]
        
        return "\n".join(lines)[:50000]
        # 多个字符串按照\n 拼接起来,只保留前50000个字符
    except Exception as e:
        return f"Error: {e}"


def run_write(path: str, content: str) -> str:
    try:
        fp = safe_path(path)
        # 转为安全路径
        fp.parent.mkdir(parents=True, exist_ok=True)
        # .parent方法是指fp的父目录,假如fp = 'a/b/c/main.py'那么fp.parent = 'a/b/c'
        # mkdir表示创建目录,parents=True表示如果父目录不存在自动创建,exist_ok表示如果目录已经存在是否报错,True表示不报错
        # 确保父目录存在,能够写入
        fp.write_text(content, encoding="utf-8")
        # 写入文件,write_text是覆盖写入,会自动关闭文件
        
        return f"Wrote {len(content)} bytes to {path}"
    except Exception as e:
        return f"Error: {e}"



# 编辑文件
def run_edit(path: str, old_text: str, new_text: str) -> str:
    # 参数说明:
    # old_text被替换的文本,new_text替换的新文本
    try:
        fp = safe_path(path)
        content = fp.read_text(encoding="utf-8")
        if old_text not in content:
            return f"Error: Text not found in {path}"
        fp.write_text(content.replace(old_text, new_text, 1), encoding="utf-8")
        # fp.write_text(content.replace(老文本,新文本,替换次数))
        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"


# -- The dispatch map: {tool_name: handler} --
# 创建一个映射表,告诉agent该调用哪些函数
TOOL_HANDLERS = {
    "bash":       lambda **kw: run_bash(kw["command"]),
    # lambda表达式:
    # lambda 参数:表达式
    # **表示长度可变,假设传入path = 'a/b/c',limit = 10
    # 这时kw里面有path有limit,kw['path'] = 'a/b/c'
    "read_file":  lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":  lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
}


# 定义工具
TOOLS = [
    {"name": "bash", "description": "Run a shell command.",
     "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "read_file", "description": "Read file contents.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write content to file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace exact text in file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}},
]


def agent_loop(messages: list):
    while True:
        response = client.messages.create(
            model=MODEL, system=SYSTEM, messages=messages,
            tools=TOOLS, max_tokens=8000,
        )
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return
        results = []
        # 收集本轮所有工具调用的执行结果                       
        for block in response.content:
            if block.type == "tool_use":
                handler = TOOL_HANDLERS.get(block.name)
                # 提取工具调用函数,还没有执行
                output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                # 执行工具函数
                print(f"> {block.name}:")
                print(output[:200])
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
        messages.append({"role": "user", "content": results})


if __name__ == "__main__":
    history = []
    while True:
        try:
            # \001/\002 tell Readline the ANSI escapes have zero display width.
            query = input("\001\033[36m\002s02 >> \001\033[0m\002")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        agent_loop(history)
        response_content = history[-1]["content"]
        if isinstance(response_content, list):
            for block in response_content:
                # hasattr(对象,属性名):查看对象是否属于该属性
                if hasattr(block, "text"):
                    print(block.text)
        print()
