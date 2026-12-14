import pytest
from grm.console import Text


def test_init():
    t = Text("01234567890123456")
    t.set_style(0, 7, fg="red")
    t.set_style(7, 9, fg="green")
    t.set_style(9, 13, fg="yellow")
    t.set_style(13, 14, fg="blue")
    t.set_style(14, 17, fg="magenta")
    print(t, "test")

    t2 = Text(t.value, _styles=t.styles)
    t2.set_style(5, 10, inverse=True)
    print(t2, "test")

    t3 = Text(t.value, _styles=t.styles)
    t3.set_style(7, 10, inverse=True)
    print(t3, "test")

    t4 = Text(t.value, _styles=t.styles)
    t4.set_style(5, 9, inverse=True)
    print(t4, "test")

    t5 = Text(t.value, _styles=t.styles)
    t5.set_style(7, 9, inverse=True)
    print(t5, "test")

    t6 = Text(t.value, _styles=t.styles)
    t6.set_style(10, 12, inverse=True)
    print(t6, "test")

    t7 = Text(t.value, _styles=t.styles)
    t7.set_style(10, 17, inverse=True)
    print(t7, "test")

    t8 = Text(t.value, _styles=t.styles)
    t8.set_style(0, 7, inverse=True)
    print(t8, "test")

    t9 = Text(t.value, _styles=t.styles)
    t9.set_style(0, 17, inverse=True)
    print(t9, "test")
