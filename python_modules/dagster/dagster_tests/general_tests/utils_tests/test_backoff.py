import asyncio
import time
from unittest.mock import AsyncMock, Mock

import pytest
from dagster._utils.backoff import async_backoff, backoff, exponential_delay_generator


class UnretryableException(Exception):
    pass


class RetryableException(Exception):
    pass


class RetryableExceptionB(Exception):
    pass


class Failer:
    def __init__(self, fails=0, exception=RetryableException):
        self.fails = fails
        self.exception = exception
        self.call_count = 0
        self.args = []
        self.kwargs = []

    def __call__(self, *args, **kwargs):
        self.call_count += 1
        self.args.append(args)
        self.kwargs.append(kwargs)

        if self.call_count <= self.fails:
            raise self.exception

        return True


def test_backoff_delay_generator():
    gen = exponential_delay_generator()
    vals = [next(gen) for _ in range(10)]

    assert vals == [0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4, 12.8, 25.6, 51.2]


@pytest.fixture
def fake_sleep_times(monkeypatch):
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)

    monkeypatch.setattr(time, "sleep", fake_sleep)
    yield sleeps


def test_backoff(fake_sleep_times):
    fn = Failer(fails=100)
    with pytest.raises(RetryableException):
        backoff(fn, retry_on=(RetryableException,), args=[3, 2, 1], kwargs={"foo": "bar"})

    assert fn.call_count == 5
    assert all([args == (3, 2, 1) for args in fn.args])
    assert all([kwargs == {"foo": "bar"} for kwargs in fn.kwargs])
    assert fake_sleep_times == [0.1, 0.2, 0.4, 0.8]

    fn = Failer()
    assert backoff(fn, retry_on=(RetryableException,), args=[3, 2, 1], kwargs={"foo": "bar"})
    assert fn.call_count == 1

    fn = Failer(fails=1)
    assert backoff(fn, retry_on=(RetryableException,), args=[3, 2, 1], kwargs={"foo": "bar"})
    assert fn.call_count == 2

    assert fake_sleep_times == [0.1, 0.2, 0.4, 0.8, 0.1]

    fn = Failer(fails=1)
    with pytest.raises(RetryableException):
        backoff(
            fn, retry_on=(RetryableException,), args=[3, 2, 1], kwargs={"foo": "bar"}, max_retries=0
        )
    assert fn.call_count == 1

    fn = Failer(fails=2)
    with pytest.raises(RetryableException):
        backoff(
            fn, retry_on=(RetryableException,), args=[3, 2, 1], kwargs={"foo": "bar"}, max_retries=1
        )
    assert fn.call_count == 2


class FalseyDelayIterator:
    def __init__(self, delays):
        self._delays = iter(delays)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._delays)

    def __bool__(self):
        return False


@pytest.mark.parametrize("make_iterator", [iter, FalseyDelayIterator])
def test_backoff_accepts_delay_iterator(fake_sleep_times, make_iterator):
    fn = Failer(fails=2)
    assert backoff(fn, retry_on=(RetryableException,), delay_generator=make_iterator([0.2, 0.5]))
    assert fake_sleep_times == [0.2, 0.5]


@pytest.mark.parametrize("make_iterator", [iter, FalseyDelayIterator])
def test_async_backoff_accepts_delay_iterator(monkeypatch, make_iterator):
    fn = Failer(fails=1)
    sleeps = []

    async def fake_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def run():
        return fn()

    assert asyncio.run(
        async_backoff(
            run,
            retry_on=lambda exc: isinstance(exc, RetryableException),
            delay_generator=make_iterator([0.3]),
        )
    )
    assert fn.call_count == 2
    assert sleeps == [0.3]


@pytest.mark.parametrize("delays", [[], [0.0, 0.0]])
def test_backoff_exhausted_delays(delays):
    errors = [RetryableException() for _ in range(len(delays) + 1)]
    fn = Mock(side_effect=errors)

    with pytest.raises(RetryableException) as exc_info:
        backoff(fn, retry_on=(RetryableException,), delay_generator=iter(delays), max_retries=4)

    assert exc_info.value is errors[-1]
    assert fn.call_count == len(errors)


@pytest.mark.parametrize("delays", [[], [0.0, 0.0]])
def test_async_backoff_exhausted_delays(delays):
    errors = [RetryableException() for _ in range(len(delays) + 1)]
    fn = AsyncMock(side_effect=errors)

    with pytest.raises(RetryableException) as exc_info:
        asyncio.run(
            async_backoff(
                fn,
                retry_on=lambda exc: isinstance(exc, RetryableException),
                delay_generator=iter(delays),
                max_retries=4,
            )
        )

    assert exc_info.value is errors[-1]
    assert fn.await_count == len(errors)
