import asyncio
import time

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


def test_backoff_accepts_delay_iterator(fake_sleep_times):
    fn = Failer(fails=2)
    assert backoff(fn, retry_on=(RetryableException,), delay_generator=iter([0.2, 0.5]))
    assert fake_sleep_times == [0.2, 0.5]


def test_async_backoff_accepts_delay_iterator():
    fn = Failer(fails=1)

    async def run():
        return fn()

    assert asyncio.run(
        async_backoff(
            run,
            retry_on=lambda exc: isinstance(exc, RetryableException),
            delay_generator=iter([0.0]),
        )
    )
    assert fn.call_count == 2
