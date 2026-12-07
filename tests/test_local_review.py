import unittest
from local_review import validate_candidate, apply_glossary, changes

class ReviewGuardTests(unittest.TestCase):
    def test_numbers_cannot_change(self):
        self.assertIsNotNone(validate_candidate('Pagou 150 reais.', 'Pagou 1500 reais.'))
    def test_negation_cannot_disappear(self):
        self.assertIsNotNone(validate_candidate('Eu não autorizei.', 'Eu autorizei.'))
    def test_small_grammar_correction_is_allowed(self):
        self.assertIsNone(validate_candidate('os caras não tem dinheiro', 'Os caras não têm dinheiro.'))
    def test_confirmed_names_only_match_whole_words(self):
        self.assertEqual(apply_glossary('Freudi e freudiano.', {'Freudi':'Freud'}), 'Freud e freudiano.')
    def test_original_and_change_are_separate(self):
        original='os caras não tem'
        candidate='Os caras não têm.'
        self.assertTrue(changes(original,candidate))
        self.assertEqual(original,'os caras não tem')
    def test_large_rewrite_is_rejected(self):
        self.assertIsNotNone(validate_candidate('A reunião será amanhã.', 'Todos decidiram cancelar a conferência definitivamente.'))

if __name__ == '__main__':
    unittest.main()
