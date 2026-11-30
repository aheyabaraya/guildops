import unittest

from check import gen_operator_chat_vectors as gen


class OperatorChatVectorsTest(unittest.TestCase):
    def test_committed_vectors_match_python_redaction(self):
        self.assertEqual(gen.main(["--check"]), 0)

    def test_vectors_hold_no_unmasked_unknown_word(self):
        data = gen.build()
        vocab = set(data["vocab_words"])
        for vector in data["redact_vectors"]:
            # Synthetic made-up tokens must be masked on the Python side too.
            self.assertNotIn("알파브라보", vector["out"])
            self.assertNotIn("가나다라마", vector["out"])
        self.assertIn("보탐", vocab)


if __name__ == "__main__":
    unittest.main()
