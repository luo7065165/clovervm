import logging
from io import StringIO


events = []


class MessageValue:
    def __str__(self):
        events.append("convert")
        logging.getLogger("logging_callbacks.inner").info("nested %s", "ok")
        return "outer"


class Fields(dict):
    def __getitem__(self, key):
        events.append(key)
        return dict.__getitem__(self, key)


stream = StringIO()
logging.basicConfig(force=True, stream=stream, level=logging.INFO,
                    format="%(name)s:%(message)s")
logger = logging.getLogger("logging_callbacks")
logger.info("value %s", MessageValue())
assert stream.getvalue() == (
    "logging_callbacks.inner:nested ok\n" +
    "logging_callbacks:value outer\n"
)
assert events == ["convert"]

fields = Fields()
fields["item"] = "mapped"
logger.info("field %(item)s", fields)
assert stream.getvalue().endswith("logging_callbacks:field mapped\n")
assert events == ["convert", "item"]


class HandlerSource:
    def __init__(self, handlers, events, error=None):
        self.handlers = iter(handlers)
        self.events = events
        self.error = error

    def __iter__(self):
        self.events.append(("iter", len(logging.root.handlers)))
        return self

    def __next__(self):
        self.events.append(("next", len(logging.root.handlers)))
        try:
            return next(self.handlers)
        except StopIteration:
            if self.error is not None:
                raise self.error
            raise


def test_supplied_handlers():
    first = logging.StreamHandler(StringIO())
    second = logging.StreamHandler(StringIO())
    third = logging.StreamHandler(StringIO())
    custom = logging.Formatter("custom: %(message)s")
    second.setFormatter(custom)
    calls = []
    source = HandlerSource((first, second, third, first), calls)
    logging.basicConfig(force=True, handlers=source, level=logging.INFO)
    assert calls == [("iter", 0), ("next", 0), ("next", 1), ("next", 2),
                     ("next", 3), ("next", 3)]
    assert logging.root.handlers == [first, second, third]
    assert first.formatter is not None and first.formatter is third.formatter
    assert second.formatter is custom
    logging.info("message")
    assert first.stream.getvalue() == third.stream.getvalue() == "INFO:root:message\n"
    assert second.stream.getvalue() == "custom: message\n"

    calls.clear()
    logging.basicConfig(handlers=source, stream=None, level=logging.ERROR)
    assert calls == [] and logging.root.level == logging.INFO
    assert logging.root.handlers == [first, second, third]

    for keyword in ("stream", "filename"):
        try:
            logging.basicConfig(force=True, handlers=source, **{keyword: None})
        except ValueError as error:
            assert str(error) == (
                "'stream' or 'filename' should not be specified together with 'handlers'"
            )
        else:
            raise AssertionError("conflicting keyword should fail")
        assert calls == [] and logging.root.handlers == []

    try:
        logging.basicConfig(handlers=source, format="invalid")
    except ValueError:
        assert calls == [] and logging.root.handlers == []
    else:
        raise AssertionError("format validation should precede iteration")

    logging.basicConfig(handlers=[], level=logging.DEBUG)
    assert logging.root.handlers == [] and logging.root.level == logging.DEBUG
    try:
        logging.basicConfig(handlers=0)
    except TypeError:
        assert logging.root.handlers == []
    else:
        raise AssertionError("a false non-iterable should fail")

    handler = logging.StreamHandler(StringIO())
    failure = RuntimeError("iterator failed")
    source = HandlerSource((handler,), calls, failure)
    try:
        logging.basicConfig(handlers=source, level=logging.ERROR, format="> %(message)s")
    except RuntimeError as error:
        assert error is failure
    else:
        raise AssertionError("iteration failure should propagate")
    assert calls == [("iter", 0), ("next", 0), ("next", 1)]
    assert logging.root.handlers == [handler] and logging.root.level == logging.DEBUG
    logging.info("partial")
    assert handler.stream.getvalue() == "> partial\n"

    replacement = logging.StreamHandler(StringIO())
    try:
        logging.basicConfig(force=True, handlers=(replacement,), filemode="w",
                            level=logging.ERROR)
    except ValueError as error:
        assert str(error) == "Unrecognised argument(s): filemode"
    else:
        raise AssertionError("filemode should fail after installing supplied handlers")
    assert logging.root.handlers == [replacement] and logging.root.level == logging.ERROR

    borrowed = StringIO()
    logging.basicConfig(force=True, handlers=None, stream=borrowed)
    assert logging.root.handlers[0].stream is borrowed


try:
    test_supplied_handlers()
finally:
    logging.basicConfig(force=True, handlers=[], level=logging.WARNING)
