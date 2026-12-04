"""
大模型调用统一封装（对应任务书 T1）

设计要点：
1. 对外只暴露 chat(prompt) -> str 和 chat_stream(prompt)，其它模块直接复用；
2. API_KEY / BASE_URL / MODEL 全部从环境变量读取，代码里不出现任何密钥；
3. 调用失败（没配 Key、网络超时、返回格式异常）一律返回友好提示，绝不让页面崩；
4. 没配 Key 时自动进入"本地演示模式"，用规则兜底生成内容，答辩现场没有 Key 也能演示完整闭环。
"""
import json
import os
import time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def load_env_file(path=None):
    """
    读取项目根目录下的 .env 文件（可选，方便本地演示）。
    已存在的真实环境变量优先级更高，不会被 .env 覆盖。
    """
    env_path = path or (BASE_DIR / ".env")
    if not env_path.exists():
        return
    try:
        with open(env_path, "r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        # .env 读取失败不影响主流程，继续用系统环境变量
        pass


class AIResult(str):
    """
    既是字符串（满足 chat(prompt) -> str 的要求），又带调用元信息：
    mode  : llm（走真实大模型） / offline（本地兜底）
    error : 失败原因（成功时为空）
    """

    def __new__(cls, text, mode="llm", error="", model=""):
        obj = str.__new__(cls, text)
        obj.mode = mode
        obj.error = error
        obj.model = model
        return obj


class LLMClient:
    """OpenAI 兼容接口的通用客户端（DeepSeek / 通义千问 / 智谱 GLM 均可直接用）"""

    def __init__(self):
        load_env_file()
        self.api_key = os.environ.get("LLM_API_KEY", "").strip()
        self.base_url = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")
        self.model = os.environ.get("LLM_MODEL", "deepseek-chat").strip()
        try:
            self.timeout = float(os.environ.get("LLM_TIMEOUT", "30"))
        except ValueError:
            self.timeout = 30.0
        try:
            self.default_temperature = float(os.environ.get("LLM_TEMPERATURE", "0.3"))
        except ValueError:
            self.default_temperature = 0.3
        # Qwen3.5 这类"思考模型"默认会先输出一大段推理（几十秒、几千 token），
        # 对聊天浮窗体验是灾难，所以默认关闭思考；确实想用推理时设 LLM_ENABLE_THINKING=1
        self.enable_thinking = os.environ.get("LLM_ENABLE_THINKING", "0").strip() == "1"
        self.last_error = ""

    # ------------------------------------------------------------------ #
    @property
    def configured(self):
        """是否配置了 API Key"""
        return bool(self.api_key)

    def _payload(self, prompt, system=None, history=None, temperature=None, stream=False):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        for item in (history or []):
            # 历史对话只保留 role / content 两个字段，避免脏数据传给模型
            if isinstance(item, dict) and item.get("content"):
                role = item.get("role") if item.get("role") in ("user", "assistant") else "user"
                messages.append({"role": role, "content": str(item["content"])})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.default_temperature if temperature is None else temperature,
            "stream": stream,
        }
        # 只有 Qwen3 系列才认识这个开关，其他模型不传，避免 400
        if not self.enable_thinking and "Qwen3" in self.model:
            payload["enable_thinking"] = False
        return payload

    def _endpoint(self):
        return f"{self.base_url}/chat/completions"

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------ #
    def chat(self, prompt, system=None, history=None, temperature=None, fallback=None):
        """
        统一调用方法：传入提示词，返回模型回答（字符串）。
        失败时不抛异常，返回 fallback 或友好提示，保证页面不崩。
        """
        prompt = (prompt or "").strip()
        if not prompt:
            return AIResult("请输入内容后再提问。", mode="offline", error="empty_prompt")

        if not self.configured:
            text = fallback or "抱歉，我暂时无法生成回答，请稍后再试。"
            return AIResult(text, mode="offline", error="no_api_key", model=self.model)

        payload = self._payload(prompt, system=system, history=history, temperature=temperature)
        # 超时/网络抖动允许重试 1 次，其余错误直接走进兜底
        for attempt in (1, 2):
            try:
                response = requests.post(
                    self._endpoint(), headers=self._headers(), json=payload,
                    timeout=(5, self.timeout),
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
                self.last_error = ""
                return AIResult(content, mode="llm", model=self.model)
            except requests.exceptions.Timeout:
                self.last_error = "大模型接口响应超时"
            except requests.exceptions.RequestException as error:
                self.last_error = f"大模型接口调用失败：{error}"
                break
            except (KeyError, IndexError, ValueError):
                self.last_error = "大模型返回内容格式异常"
                break
            if attempt == 1:
                time.sleep(0.5)

        text = fallback or f"【提示】{self.last_error}，请稍后再试，或检查 API Key / 网络配置。"
        return AIResult(text, mode="offline", error=self.last_error or "call_failed", model=self.model)

    def chat_stream(self, prompt, system=None, history=None, temperature=None, fallback=None):
        """
        流式输出（对应任务书 T7）：逐段 yield 文本。
        没有 Key / 调用失败时，同样对兜底文案做"逐字输出"，前端体验一致。
        """
        prompt = (prompt or "").strip()
        if not prompt:
            yield "请输入内容后再提问。"
            return

        if not self.configured:
            text = fallback or "抱歉，我暂时无法生成回答，请稍后再试。"
            for piece in _split_for_typing(text):
                time.sleep(0.02)
                yield piece
            return

        payload = self._payload(prompt, system=system, history=history,
                               temperature=temperature, stream=True)
        try:
            response = requests.post(
                self._endpoint(), headers=self._headers(), json=payload,
                timeout=(5, self.timeout), stream=True,
            )
            response.raise_for_status()
            # SSE 必须是 UTF-8：不能交给 requests 猜编码，否则中文会乱码
            for raw_line in response.iter_lines(decode_unicode=False):
                if not raw_line:
                    continue
                try:
                    line = raw_line.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                line = line.strip()
                if line.startswith("data:"):
                    line = line[5:].strip()
                if line == "[DONE]":
                    break
                try:
                    chunk = json.loads(line)
                    delta = chunk["choices"][0].get("delta", {}).get("content") or ""
                except (KeyError, IndexError, ValueError):
                    continue
                if delta:
                    yield delta
            self.last_error = ""
            return
        except requests.exceptions.Timeout:
            self.last_error = "大模型接口响应超时"
        except requests.exceptions.RequestException as error:
            self.last_error = f"大模型接口调用失败：{error}"
        except ValueError:
            self.last_error = "大模型返回内容格式异常"

        text = fallback or f"【提示】{self.last_error}，请稍后再试。"
        for piece in _split_for_typing(text):
            time.sleep(0.02)
            yield piece


def _split_for_typing(text, size=8):
    """把文本切成小块，用于本地演示模式模拟逐字输出"""
    return [text[i:i + size] for i in range(0, len(text), size)]


# 全局单例，视图直接 import 使用
client = LLMClient()
