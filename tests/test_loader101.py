"""Unit tests for Loader101 and prerate retry handling."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Sequence

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By

import prerate
from loader101 import Loader101
from trueskill_system import System


class FakeElement:
    """Minimal element double holding text."""

    def __init__(self, text: str) -> None:
        self.text = text


class FakeBrowser:
    """Minimal WebDriver double tracking thread ids and overlap."""

    def __init__(
        self,
        pages: dict[str, list[tuple[list[str], list[str]]]],
        *,
        gate: threading.Event | None = None,
        entered: threading.Event | None = None,
        delay: float = 0.0,
    ) -> None:
        self.pages = pages
        self.gate = gate
        self.entered = entered
        self.delay = delay
        self.current_url = ""
        self.poll_index: dict[str, int] = {}
        self.last_index: dict[str, int] = {}
        self.threads: list[int] = [threading.get_ident()]
        self.quit_threads: list[int] = []
        self.active = 0
        self.max_active = 0

    def get(self, url: str) -> None:
        """Records thread id and selects the current page URL."""
        self.threads.append(threading.get_ident())
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            self.current_url = url
            if self.entered is not None:
                self.entered.set()
            if self.gate is not None:
                self.gate.wait(timeout=2.0)
            if self.delay:
                time.sleep(self.delay)
        finally:
            self.active -= 1

    def find_elements(self, by: str, value: str) -> Sequence[FakeElement]:
        """Returns configured elements for the 2023 CSS class selectors."""
        assert by == By.CLASS_NAME
        self.threads.append(threading.get_ident())
        polls = self.pages[self.current_url]
        idx = self.poll_index.get(self.current_url, 0)
        if value == "sc-brCFrO.llgNfC":
            self.last_index[self.current_url] = idx
            self.poll_index[self.current_url] = min(idx + 1, len(polls) - 1)
            return [FakeElement(item) for item in polls[idx][0]]
        if value == "sc-fIavCj.hgGkLI":
            chosen = self.last_index[self.current_url]
            return [FakeElement(item) for item in polls[chosen][1]]
        raise AssertionError(f"Unexpected selector: {value}")

    def quit(self) -> None:
        """Records the thread id where quit runs."""
        self.quit_threads.append(threading.get_ident())


def test_convert_to_ranks_tuple_key_and_ties() -> None:
    loader = Loader101(sleep=lambda _: None)
    try:
        names, ranks = loader.convert_to_ranks(
            [
                ["carol", "10", "5"],
                ["alice", "100", "150"],
                ["bob", "99", "0"],
                ["dave", "10", "5"],
            ]
        )
        assert names == ["alice", "bob", "carol", "dave"]
        assert ranks == [1, 2, 3, 3]
        assert loader.convert_to_ranks([]) == ([], [])
    finally:
        loader.close()


def test_lazy_creation_and_unused_close() -> None:
    created = 0

    def factory() -> FakeBrowser:
        nonlocal created
        created += 1
        return FakeBrowser({})

    loader = Loader101(browser_factory=factory, sleep=lambda _: None)
    assert created == 0
    loader.close()
    loader.close()
    assert created == 0

    with pytest.raises(RuntimeError, match="closed"):
        loader.get_list("https://pk.101weiqi.com/pk/door/room/1")


def test_get_list_polling_timeout_and_mismatch() -> None:
    url_ok = "https://pk.101weiqi.com/pk/door/room/1"
    url_empty = "https://pk.101weiqi.com/pk/door/room/2"
    url_short = "https://pk.101weiqi.com/pk/door/room/3"
    pages = {
        url_ok: [([], []), (["alice", "bob"], ["5", "1", "8", "0"])],
        url_empty: [([], [])],
        url_short: [(["alice", "bob"], ["5", "1", "8"])],
    }
    browser = FakeBrowser(pages)
    sleeps: list[float] = []
    loader = Loader101(browser_factory=lambda: browser, sleep=sleeps.append)
    try:
        assert loader.get_list(url_ok) == (["bob", "alice"], [1, 2])
        assert sleeps == [0.5, 0.5]

        sleeps.clear()
        with pytest.raises(FileNotFoundError):
            loader.get_list(url_empty)
        assert len(sleeps) == 15

        with pytest.raises(ValueError, match="match"):
            loader.get_list(url_short)
    finally:
        loader.close()


def test_fetch_list_thread_affinity_serialization_and_nonblocking() -> None:
    async def run() -> None:
        url1 = "https://pk.101weiqi.com/pk/door/room/10"
        url2 = "https://pk.101weiqi.com/pk/door/room/11"
        gate = threading.Event()
        entered = threading.Event()
        pages = {
            url1: [(["alice", "bob"], ["3", "0", "1", "2"])],
            url2: [(["alice", "bob"], ["1", "2", "3", "0"])],
        }
        created: list[FakeBrowser] = []

        def factory() -> FakeBrowser:
            instance = FakeBrowser(pages, gate=gate, entered=entered)
            created.append(instance)
            return instance

        loader = Loader101(browser_factory=factory, sleep=lambda _: None)
        ticks = 0
        task1 = asyncio.create_task(loader.fetch_list(url1))
        task2 = asyncio.create_task(loader.fetch_list(url2))
        deadline = time.monotonic() + 2.0
        while not entered.is_set():
            assert time.monotonic() < deadline, "Worker did not start"
            ticks += 1
            await asyncio.sleep(0.005)
        for _ in range(3):
            ticks += 1
            await asyncio.sleep(0.005)
        gate.set()
        res1, res2 = await asyncio.gather(task1, task2)
        await loader.aclose()
        await loader.aclose()

        assert ticks >= 3
        assert res1 == (["alice", "bob"], [1, 2])
        assert res2 == (["bob", "alice"], [1, 2])
        assert len(created) == 1
        browser = created[0]
        assert browser.max_active == 1
        all_threads = set(browser.threads) | set(browser.quit_threads)
        assert len(all_threads) == 1
        assert threading.get_ident() not in all_threads
        assert len(browser.quit_threads) == 1

        with pytest.raises(RuntimeError, match="closed"):
            await loader.fetch_list(url1)

    asyncio.run(run())


def test_prerate_rate_url_retries_unknown_players(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbid_firefox() -> object:
        raise AssertionError("Firefox must not start")

    monkeypatch.setattr(webdriver, "Firefox", forbid_firefox)

    class StubLoader:
        """Loader double returning fixed room output."""

        def get_list(self, url: str) -> tuple[list[str], list[int]]:
            """Returns two ranked players."""
            assert url == "https://pk.101weiqi.com/pk/door/room/99"
            return ["alice", "bob"], [1, 2]

    system = System()
    prerate.rate_url(
        system,
        StubLoader(),
        "https://pk.101weiqi.com/pk/door/room/99",
    )
    assert set(system.players) == {"alice", "bob"}
    assert system.get_rating("alice") > system.get_rating("bob")
