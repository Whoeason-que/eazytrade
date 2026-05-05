import pickle
import socket
import struct
import subprocess
import time
from datetime import datetime

from loguru import logger
from nanoquant import RustAccount  # pylint: disable=import-error
from polars import DataFrame
from user._global import (
    ACCOUNT_ID,
    ACCOUNT_TYPE,
    AUTH_KEY,
    LISTENER_ADDRESS,
    QMT_EXE_PATH,
    QMT_USERDATA,
)
from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback
from xtquant.xttype import StockAccount, XtPosition


class MyXtQuantTraderCallback(XtQuantTraderCallback):
    def __init__(self, acc: RustAccount):
        self.rs_account = acc

    def on_connected(self):
        """
        连接成功推送
        """
        pass

    def on_disconnected(self):
        """
        连接断开推送
        """
        pass

    def on_account_status(self, status):
        """
        :param status: XtAccountStatus对象
        :return:
        """
        pass

    def on_stock_asset(self, asset):
        """
        :param asset: XtAsset对象
        :return:
        """
        pass

    def on_stock_order(self, order):
        """
        :param order: XtOrder对象
        :return:
        """
        pass

    def on_stock_trade(self, trade):
        """
        :param trade: XtTrade对象
        :return:
        """
        pass

    def on_stock_position(self, position):
        """
        :param position: XtPosition对象
        :return:
        """
        pass

    def on_order_error(self, order_error):
        """
        :param order_error: XtOrderError 对象
        :return:
        """
        pass

    def on_cancel_error(self, cancel_error):
        """
        :param cancel_error:XtCancelError 对象
        :return:
        """
        pass

    def on_order_stock_async_response(self, response):
        """
        :param response: XtOrderResponse 对象
        :return:
        """
        pass

    def on_cancel_order_stock_async_response(self, response):
        """
        :param response: XtCancelOrderResponse 对象
        :return:
        """
        pass

    def on_smt_appointment_async_response(self, response):
        """
        :param response: XtSmtAppointmentResponse 对象
        :return:
        """
        pass

    def on_bank_transfer_async_response(self, response):
        """
        :param response: XtBankTransferResponse 对象
        :return:
        """
        pass

    def on_ctp_internal_transfer_async_response(self, response):
        """
        :param response: XtBankTransferResponse 对象
        :return:
        """
        pass


class Broker:
    def __init__(self):
        now = time.time()
        self.rs_account = RustAccount.load("S:\\Newbase\\user_data\\accounts\\test_account")
        self.trader = XtQuantTrader(
            QMT_USERDATA,
            int(datetime.now().timestamp()),
            MyXtQuantTraderCallback(self.rs_account),
        )
        self.account = StockAccount(ACCOUNT_ID, ACCOUNT_TYPE)
        self.trader.start()
        logger.info(f"初始化Broker完成,耗时 {time.time() - now:.2f} 秒")

    def connect(self):
        """启动量化交易软件并建立连接"""
        now = time.time()
        try:
            if self.trader.connect() != 0:
                raise Exception("建立交易连接失败")
            logger.info("建立交易连接成功")
            if self.trader.subscribe(self.rs_account) != 0:
                raise Exception("订阅交易失败")
            logger.info("订阅交易成功")
        except Exception as e:
            logger.warning(f"连接尝试失败: {e}")
            try:
                subprocess.Popen([QMT_EXE_PATH])
            except FileNotFoundError:
                logger.error(f"错误:找不到指定的程序文件!\n请检查路径是否正确:\n{QMT_EXE_PATH}")
                return False
            timeout = 60
            start_time = time.time()
            while time.time() - start_time < timeout:
                try:
                    time.sleep(0.5)
                    if self.trader.connect() != 0 and self.trader.subscribe(self.rs_account) != 0:
                        logger.info("连接成功")
                        return True
                except Exception as e:
                    logger.error(f"重试连接失败: {e}")
            logger.error(f"等待服务超时 ({timeout}秒)")
            return False
        logger.info(f"连接建立完成,耗时 {time.time() - now:.2f} 秒")
        return True

    def close(self):
        """关闭连接"""
        try:
            self.trader.stop()
            logger.info("连接已关闭")
        except Exception as e:
            logger.error(f"关闭连接失败: {e}")

    def receive(self, command, payload):
        """mcp接收命令并获取响应"""
        try:
            if command == "shutdown":
                self.close()
                return "shutdown_ack", "Broker已关闭"
            elif command == "ping":
                return "pong", None
            elif command == "order":
                # check the payload
                requirement = ["strategy_name", "symbol", "otype", "weight"]
                if isinstance(payload, DataFrame) and all(
                    col in payload.columns for col in requirement
                ):
                    ass = self.trader.query_stock_asset(self.account)
                    if ass is None:
                        logger.error("查询账户资产失败")
                        return "error", "查询账户资产失败"

                    positions: list[XtPosition] = self.trader.query_stock_positions(self.account)
                    hold_shares: dict[str, float] = {
                        pos.stock_code: pos.volume for pos in positions
                    }
                    market_map: dict[str, float] = {
                        pos.stock_code: pos.last_price for pos in positions
                    }
                    available_shares: dict[str, float] = {
                        pos.stock_code: pos.can_use_volume for pos in positions
                    }

                    df = self.rs_account.receive(
                        py_df=payload,
                        total_asset=ass.total_asset,
                        market_map=market_map,
                        hold_shares=hold_shares,
                        available_shares=available_shares,
                    )
                    print(df)
            else:
                logger.warning(f"未知命令: {command}")
                return "error", f"未知命令: {command}"
        except Exception as e:
            logger.error(f"发送命令时出错: {e}")
            return "error", str(e)


def handle_client(conn, broker):
    """处理客户端连接"""
    try:
        # 1. 接收认证密钥
        key_len_bytes = conn.recv(4)
        if len(key_len_bytes) < 4:
            logger.warning("客户端断开连接(认证密钥长度)")
            return
        key_len = struct.unpack(">I", key_len_bytes)[0]
        received_key = conn.recv(key_len)

        # 验证密钥
        if received_key != AUTH_KEY:
            logger.warning("认证失败:密钥不匹配")
            conn.close()
            return

        logger.info("客户端认证成功")
        conn.send(b"OK")  # 发送认证成功信号

        # 2. 处理命令循环
        while True:
            # 读取消息长度(4字节,大端序)
            len_bytes = conn.recv(4)
            if len(len_bytes) < 4:
                logger.info("客户端断开连接")
                break

            msg_len = struct.unpack(">I", len_bytes)[0]
            if msg_len == 0:
                logger.warning("收到长度为0的消息")
                break

            # 读取消息内容
            msg_bytes = b""
            while len(msg_bytes) < msg_len:
                chunk = conn.recv(msg_len - len(msg_bytes))
                if not chunk:
                    logger.info("连接中断")
                    return
                msg_bytes += chunk

            # 反序列化命令
            try:
                command, payload = pickle.loads(msg_bytes)
                response = broker.receive(command, payload)
                # 使用协议 4 以确保与 Rust serde_pickle 兼容
                response_bytes = pickle.dumps(response, protocol=4)

                # 发送响应长度和内容
                response_len = len(response_bytes)
                conn.send(struct.pack(">I", response_len))
                conn.send(response_bytes)
            except Exception as e:
                logger.error(f"处理命令时出错: {e}")
                error_response = ("error", str(e))
                error_bytes = pickle.dumps(error_response, protocol=4)
                error_len = len(error_bytes)
                conn.send(struct.pack(">I", error_len))
                conn.send(error_bytes)

    except Exception as e:
        logger.error(f"处理客户端时出错: {e}")
    finally:
        conn.close()


if __name__ == "__main__":
    broker = Broker()
    broker.connect()

    # 创建 socket 服务器
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind(LISTENER_ADDRESS)
    server_socket.listen(5)

    logger.info(f"Socket 服务器启动成功,监听地址: {LISTENER_ADDRESS}")

    try:
        while True:
            conn, addr = server_socket.accept()
            logger.info(f"新客户端连接: {addr}")
            handle_client(conn, broker)
    except KeyboardInterrupt:
        logger.info("服务器关闭")
    finally:
        server_socket.close()
        broker.close()
