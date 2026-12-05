import unittest


class TestSmoke(unittest.TestCase):
    def test_math_still_works(self) -> None:
        self.assertEqual(2 + 2, 4)


if __name__ == "__main__":
    unittest.main()
