import vibequant


def test_package_imports_and_has_version():
    assert isinstance(vibequant.__version__, str)
    assert vibequant.__version__.count(".") == 2
