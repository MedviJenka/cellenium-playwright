import logfire
from dataclasses import dataclass
from functools import cached_property
from typing import Literal, Optional
from cellenium.settings import Config

LogLevel = Literal["info", "error", "debug", "warning", "fatal"]


@dataclass
class Logger:

    name: str

    @cached_property
    def config(self):
        return logfire.configure(token=Config.LOGFIRE_TOKEN, send_to_logfire="if-token-present")

    def fire(self, message: str, level: Optional[LogLevel] = 'info', **attributes: object) -> None:
        with self.config.span(self.name):
            match level:
                case "info":
                    self.config.info(message, **attributes)
                case "error":
                    self.config.error(message, **attributes)
                case "debug":
                    self.config.debug(message, **attributes)
                case "warning":
                    self.config.warning(message, **attributes)
                case "fatal":
                    self.config.fatal(message, **attributes)
                case _:
                    self.config.info(message, **attributes)


if __name__ == "__main__":
    logger = Logger(name="app")
    logger.fire(message="hi")
