"""Selenium loader for 101weiqi room scoreboards."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Sequence
from typing import Protocol

from selenium import webdriver
from selenium.webdriver.common.by import By

_NAME_CLASS = "sc-brCFrO.llgNfC"
_WIN_LOSS_CLASS = "sc-fIavCj.hgGkLI"
_MAX_ATTEMPTS = 15
_POLL_DELAY_SECONDS = 0.5
_SCORE_MISMATCH = "Win/loss count does not match player count."


class _Element(Protocol):
    """Subset of a Selenium WebElement used by Loader101."""

    @property
    def text(self) -> str:
        """Returns the visible element text."""


class _Browser(Protocol):
    """Subset of a Selenium WebDriver used by Loader101."""

    def get(self, url: str) -> None:
        """Navigates the browser to url."""

    def find_elements(self, by: str, value: str) -> Sequence[_Element]:
        """Returns matching elements for the locator."""

    def quit(self) -> None:
        """Closes the browser session."""


def _default_browser() -> _Browser:
    """Starts a Firefox WebDriver instance."""
    return webdriver.Firefox()


def _rank_key(record: Sequence[str | int]) -> tuple[int, int]:
    """Returns a sort key with higher wins and fewer losses first."""
    return -int(record[1]), int(record[2])


class Loader101:
    """Loads and ranks player results from a 101weiqi room page."""

    def __init__(
        self,
        data_dir: str | None = None,
        browser_factory: Callable[[], _Browser] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        factory = browser_factory or _default_browser
        self.browser = factory()
        self.data_dir = data_dir
        self._sleep = sleep

    def get_list(self, url: str) -> tuple[list[str], list[int]]:
        """Fetches a room scoreboard and returns sorted names and ranks."""
        browser = self.browser
        browser.get(url)
        name_list: Sequence[_Element] = []
        attempts = 0
        while not name_list and attempts < _MAX_ATTEMPTS:
            self._sleep(_POLL_DELAY_SECONDS)
            name_list = browser.find_elements(By.CLASS_NAME, _NAME_CLASS)
            attempts += 1

        if not name_list:
            print("No scoreboard found for room URL.")
            raise FileNotFoundError(url)

        win_loss_list = browser.find_elements(By.CLASS_NAME, _WIN_LOSS_CLASS)
        if len(win_loss_list) < 2 * len(name_list):
            raise ValueError(_SCORE_MISMATCH)

        record_list: list[list[str]] = []
        for idx, element in enumerate(name_list):
            wins = win_loss_list[2 * idx].text
            losses = win_loss_list[2 * idx + 1].text
            record_list.append([element.text, wins, losses])
        return self.convert_to_ranks(record_list)

    def convert_to_ranks(
        self,
        record_list: Sequence[Sequence[str | int]],
    ) -> tuple[list[str], list[int]]:
        """Orders records by wins and losses and assigns dense ranks."""
        sorted_records = sorted(record_list, key=_rank_key)
        ranks: list[int] = []
        rank = 0
        last_score: tuple[int, int] | None = None
        for record in sorted_records:
            score = _rank_key(record)
            if score != last_score:
                rank += 1
                last_score = score
            ranks.append(rank)
        return [str(record[0]) for record in sorted_records], ranks
