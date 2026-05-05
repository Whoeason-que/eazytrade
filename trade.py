import builtins
import contextlib
import os
import pickle
import socket
import struct
import subprocess
import sys
import time

from loguru import logger


class Trader:
    def __init__(self):
        self.s

    def _connect_broker(self) -> bool:
        """建立Socket连接到Broker"""
        try:
            self.s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.s.connect(os.environ.get("LISTENER_ADDRESS"))

            # 发送认证密钥
            self.s.send(struct.pack(">I", len(os.environ.get("AUTH_KEY"))))
            self.s.send(os.environ.get("AUTH_KEY"))

            # 等待认证响应
            auth_response = self.s.recv(2)
            if auth_response != b"OK":
                logger.error("Broker认证失败")
                self.s.close()
                self.s = None
                return False

            logger.info("Broker连接成功")
            return True
        except Exception as e:
            logger.warning(f"连接Broker失败: {e}")
            if self.s:
                self.s.close()
                self.s = None
            return False

    def _send_command(self, command: str, payload):
        """发送命令到Broker并接收响应"""
        if self.s is None:
            logger.error("Socket连接未建立")
            return None

        try:
            # 序列化命令
            msg_bytes = pickle.dumps((command, payload), protocol=4)
            msg_len = len(msg_bytes)

            # 发送长度和数据
            self.s.send(struct.pack(">I", msg_len))
            self.s.send(msg_bytes)

            # 接收响应长度
            response_len_bytes = self.s.recv(4)
            if len(response_len_bytes) < 4:
                logger.error("接收响应长度失败")
                return None

            response_len = struct.unpack(">I", response_len_bytes)[0]

            # 接收响应数据
            response_bytes = b""
            while len(response_bytes) < response_len:
                chunk = self.s.recv(response_len - len(response_bytes))
                if not chunk:
                    logger.error("连接中断")
                    return None
                response_bytes += chunk

            # 反序列化响应
            response_command, response_payload = pickle.loads(response_bytes)
            logger.debug(f"收到响应: {response_command}")
            return response_command, response_payload

        except Exception as e:
            logger.error(f"发送命令失败: {e}")
            return None

    def ping(self) -> bool:
        """测试Broker连接"""
        if self.s is None and not self._connect_broker():
            self._start_broker()
            time.sleep(1)  # 等待broker启动
            if not self._connect_broker():
                return False

        response = self._send_command("ping", None)
        if response and response[0] == "pong":
            logger.info("Broker连接正常")
            return True
        return False

    @staticmethod
    def _start_broker():
        """启动Broker服务"""
        try:
            cmd = [sys.executable, "-m", "localbroker.brokers.qmt"]
            if os.name == "nt":
                subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(cmd, start_new_session=True)
            logger.info("Broker服务启动中...")
        except Exception as e:
            logger.error(f"启动Broker服务失败: {e}")

    def __del__(self):
        """清理资源"""
        if self.s:
            with contextlib.suppress(builtins.BaseException):
                self.s.close()
