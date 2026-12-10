import pytest

from partloop import pipeline


@pytest.fixture(scope="session")
def bundle():
    # 14 months keeps the suite quick while leaving test months after the 12-month split
    return pipeline.build(seed=3, days=430)
