from dagster_shared.utils.cached_method import cached_method


def test_cached_method_distinguishes_str_and_int_keys() -> None:
    calls: list[str | int] = []

    class Reader:
        @cached_method
        def read(self, key: str | int) -> str:
            calls.append(key)
            return f"value for {key!r}"

    reader = Reader()
    assert reader.read("1") == "value for '1'"
    assert reader.read(1) == "value for 1"
    assert calls == ["1", 1]
