#!/usr/bin/env python3
# Harness: the loop -- the model's first connection to the real world.
"""
s01_agent_loop.py - The Agent Loop

The entire secret of an AI coding agent in one pattern:

    while stop_reason == "tool_use":
        response = LLM(messages, tools)
        execute tools
        append results

    +----------+      +-------+      +---------+
    |   User   | ---> |  LLM  | ---> |  Tool   |
    |  prompt  |      |       |      | execute |
    +----------+      +---+---+      +----+----+
                          ^               |
                          |   tool_result |
                          +---------------+
                          (loop continues)

This is the core loop: feed tool results back to the model
until the model decides to stop. Production agents layer
policy, hooks, and lifecycle controls on top.
"""

import os

import subprocess
# 从python程序启动和管理外部程序
try:
    import readline
    # #143 UTF-8 backspace fix for macOS libedit
    readline.parse_and_bind('set bind-tty-special-chars off')
    readline.parse_and_bind('set input-meta on')
    readline.parse_and_bind('set output-meta on')
    readline.parse_and_bind('set convert-meta off')
    readline.parse_and_bind('set enable-meta-keybindings on')
except ImportError:
    pass

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv(override=True)
# override参数是指当系统环境变量和.env文件里面有同名变量时谁优先
# True表示优先使用.env文件里面的变量


# if os.getenv("ANTHROPIC_BASE_URL"):
#     os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)

client = Anthropic(
    base_url = os.getenv("ANTHROPIC_BASE_URL"),
    auth_token = os.getenv("ANTHROPIC_AUTH_TOKEN")
)
# 创建一个Anthropic客户端对象
MODEL = os.environ["MODEL_ID"]
# 获取MODEL对象,可修改

SYSTEM = f"You are a coding agent at {os.getcwd()}. Use bash to solve tasks. Act, don't explain."
# 创建一个提示词



# 创建工具,里面只有一个工具
TOOLS = [{
    "name": "bash",
    "description": "Run a shell command.",
    "input_schema": {
        "type": "object",
        # 表示整个工具输入的必须是一个对象
        "properties": {"command": {"type": "string"}},
        # 列出对象可以有哪些字段
        # 必须含有command字段,他的类型必须是字符串
        "required": ["command"],
        # 必须要有command
    },
}]


def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    # 定义危险行为:递归删除根目录,提升权限,关机,重启
    if any(d in command for d in dangerous):
        # any关键字:只要有一个为True结果为True
        return "Error: Dangerous command blocked"
    try:
        r = subprocess.run(command, shell=True, cwd=os.getcwd(),
                           capture_output=True, text=True, errors="replace", timeout=120)
        # subprocess这个库是让python能够调用操作系统
        # command表示需要执行的命令,shell表示启动cmd.exe,cwd表示指定子进程的工作目录,
        # capture_output表示捕获执行时的标准输出和标准错误输出
        # text=True表示输出的是字符串str类型
        # 在不同计算机上面的编码标准可能不一样,当输出python不认识的字符的时候,errros就起到作用了,编码错误的字符就使用"replace"代替,就会防止出现因为编码错误导致程序中断的问题
        # timeout表示命令最多执行120s
        out = (r.stdout + r.stderr).strip()
        # 把标准输出和标准错误输出拼接到一起,传给out
        return out[:50000] if out else "(no output)"
        # 返回前50000个字符,如果out为空返回no output

    except subprocess.TimeoutExpired:
        return "Error: Timeout (120s)"
    except (FileNotFoundError, OSError) as e:
        return f"Error: {e}"


# -- The core pattern: a while loop that calls tools until the model stops --
def agent_loop(messages: list):
    while True:
        response = client.messages.create(
            # 使用client.messages.create方法正式向大模型发送http请求
            model=MODEL, system=SYSTEM, messages=messages,
            tools=TOOLS, max_tokens=8000,
            '''
            指定参数:
            model表示使用什么模型
            system表示上面写的提示词
            messages传进这个函数的值
            tools能够指定的工具
            max_tokens最多生成8000个tokens
            '''
        )
        # Append assistant turn
        messages.append({"role": "assistant", "content": response.content})
        # 将模型的回答传入messages
        # If the model didn't call a tool, we're done
        if response.stop_reason != "tool_use":
            return
        # 如果不需要工具调用了就直接返回
        '''
        这里有一个stop_reason属性,表示停止原因,一般有以下几个
        end_turn正常结束
        tool_use调用工具
        max_tokens达到了最大生成token上限
        stop_sequence遇到指定停止序列
        '''

        # Execute each tool call, collect results
        results = []
        # 这里的results表示保存本轮模型请求的所有工具执行结果
        '''
        例子
        工具调用1:查看python版本
        工具调用2:查看当前目录
        工具调用3:查看已安装依赖
        '''


        for block in response.content:
            if block.type == "tool_use":
                print(f"\033[33m$ {block.input['command']}\033[0m")
                '''
                前面的'\'加数字表示的是字体颜色的设置,无需过多关注主要是里面的内容
                调用大模型的返回值都是一个一个块组成的,遍历每一个块,如果是工具调用
                打印出来,前面定义的tools里面有command这个参数

                '''
                output = run_bash(block.input["command"])
                # 这一步是真正的调用工具

'''
        可能对上面的command不太理解做出解释
        例子:
        加入我现在要查看我的python版本,我把这一段话输入终端之后,会把这段话发给大模型
        大模型看到了我的要求之后,给出了终端的命令python--version
        然后我就会打印一个特别的颜色的python==version
        如果没有这个agent的话,那么就需要我自己把这个命令发给终端,需要我自己操作,作为一个中介
        但是我现在,给了她这个工具,那么就不需要我这个中介了


'''
                print(output[:200])
                # 打印执行的结果

                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output})
                # 把这一轮的工具调用加入到results里面
        messages.append({"role": "user", "content": results})
        # 这里的role是user不是assistant,我觉得是为了模仿用户的行为


if __name__ == "__main__":
    history = []
    # 历史记录
    while True:
        try:
            # \001/\002 tell Readline the ANSI escapes have zero display width.
            query = input("\001\033[36m\002s01 >> \001\033[0m\002")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        # 把用户的需求传入上下文
        agent_loop(history)
        response_content = history[-1]["content"]
        # 获取最后一条消息
        if isinstance(response_content, list):
            for block in response_content:
                if hasattr(block, "text"):
                    # 这里有一个python的内置函数hasattr()检查某个对象是否具有某个属性
                    # 返回的内容可能有多种类型,也可能是TOOLS_USE,
                    # 如果当前内容块有text属性的话,把他当成文本内容处理

                    print(block.text)
                    # 打印
        print()
