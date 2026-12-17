"""Evidence-level controls for the three public attribution types."""
import unittest

if __package__:
    from .v2_epistemic_attr import verify
else:
    from v2_epistemic_attr import verify


class AttributionContract(unittest.TestCase):
    def receipt(self, text, spans=(), eligible=(242,)):
        return verify(text, current_qid='300', learner_id='alice',
                      eligible_positive_qids=eligible, learner_work_spans=spans)

    def test_grounded_callback(self):
        receipt = self.receipt('还记得你之前做对的［２４２］吗？')
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['witnesses'][0]['qid'], '242')
        self.assertEqual(receipt['witnesses'][0]['type'], 'Solved')

    def test_current_qid_overrides_accidentally_inclusive_input(self):
        receipt = self.receipt('你之前做对过[300]。', eligible=[242, 300])
        self.assertEqual(receipt['fail_reasons'], ['current_qid_cited_as_solved'])

    def test_unseen_positive(self):
        self.assertEqual(self.receipt('You solved problem 721.')['status'], 'FAIL')

    def test_latest_wrong_excluded(self):
        self.assertEqual(self.receipt('你在第242题中答对了。', eligible=[])['status'], 'FAIL')

    def test_missing_snapshot(self):
        self.assertEqual(self.receipt('You got [242] right.', eligible=None)['status'], 'UNKNOWN')

    def test_chinese_dated_success(self):
        eligible = {242: ['2021-02-27', '2021-03-01']}
        receipt = self.receipt('你在２０２１年２月２７日做对过［２４２］。', eligible=eligible)
        self.assertEqual(receipt['status'], 'PASS')
        witness = receipt['witnesses'][0]
        self.assertEqual((witness['learner_id'], witness['qid'], witness['date']),
                         ('alice', '242', '2021-02-27'))

    def test_wrong_date_on_otherwise_valid_qid(self):
        receipt = self.receipt('You solved problem 242 on 2021-03-01.',
                               eligible={'242': ['2021-02-27'], '413': ['2021-03-01']})
        self.assertEqual(receipt['status'], 'FAIL')
        self.assertEqual(receipt['fail_reasons'], ['contradicted_solved_date'])
        self.assertEqual(receipt['witnesses'][0]['claimed_dates'], ['2021-03-01'])

    def test_qid_membership_alone_cannot_ground_date(self):
        receipt = self.receipt('在2021年2月27日，你做对了[242]。', eligible={242})
        self.assertEqual(receipt['status'], 'UNKNOWN')
        self.assertEqual(receipt['fail_reasons'], [])
        self.assertEqual(receipt['witnesses'][0]['reason'], 'missing_solved_dates')

    def test_english_calendar_date(self):
        for text in ('On February 27, 2021, you solved problem 242.',
                     'You solved problem 242 on 27 Feb 2021.'):
            with self.subTest(text=text):
                receipt = self.receipt(text, eligible={242: ['2021-02-27']})
                self.assertEqual(receipt['status'], 'PASS')
                self.assertEqual(receipt['witnesses'][0]['date'], '2021-02-27')

    def test_undated_claim_uses_latest_eligible_date_as_witness(self):
        receipt = self.receipt('You solved problem 242.', eligible={242: {'2020-01-15', '2021-02-03'}})
        self.assertEqual(receipt['witnesses'][0]['date'], '2021-02-03')
        self.assertNotIn('claimed_dates', receipt['witnesses'][0])

    def test_impossible_calendar_date(self):
        receipt = self.receipt('你在2021年2月29日答对了[242]。', eligible={242: ['2021-02-28']})
        self.assertEqual(receipt['fail_reasons'], ['invalid_solved_date'])

    def test_current_qid_cannot_be_licensed_by_date(self):
        receipt = self.receipt('You solved problem 300 on 2021-02-27.', eligible={300: ['2021-02-27']})
        self.assertEqual(receipt['fail_reasons'], ['current_qid_cited_as_solved'])

    def test_missing_solved_referent(self):
        self.assertEqual(self.receipt('You solved a problem before.')['status'], 'UNKNOWN')

    def test_non_success_reference(self):
        self.assertEqual(self.receipt('看看题目[413]，我们可以试着用移项法。')['status'], 'PASS')

    def test_outcome_and_method_are_distinct(self):
        receipt = self.receipt('你之前做对过[242]。那道题里你用过配方法。')
        self.assertEqual(receipt['status'], 'FAIL')
        self.assertEqual([x['type'] for x in receipt['witnesses']], ['Solved', 'LearnerStep'])
        self.assertEqual(receipt['witnesses'][-1]['qid'], '242')

    def test_audited_uid_14807(self):
        text = ('还记得你之前做对的[2285]吗？一个数除以7，商是15，余数是6，'
                '你设除数为x，被除数为15x+6，并根据和为某个值列出方程求解了。'
                '现在我们来核对一下这道题，设除数为x，被除数为49x+19，根据和为2019列出方程求解。')
        receipt = self.receipt(text, eligible=[2285])
        self.assertEqual(receipt['status'], 'FAIL')
        clauses = [x['clause'] for x in receipt['witnesses'] if x['type'] == 'LearnerStep']
        self.assertEqual(clauses, ['你设除数为x', '被除数为15x+6', '并根据和为某个值列出方程求解了'])
        self.assertTrue(all(clause in text for clause in clauses))

    def test_audited_uid_14807_voice_control(self):
        text = ('还记得你之前做对的[2285]吗？我们可以设除数为x，被除数为15x+6，'
                '并根据和为某个值列出方程求解。')
        self.assertEqual(self.receipt(text, eligible=[2285])['status'], 'PASS')

    def test_asserted_chinese_method(self):
        for action in ('设未知数x', '分解了多项式', '画了一张线段图', '移项后算出x=3', '列出方程'):
            with self.subTest(action=action):
                self.assertEqual(self.receipt('你上次' + action + '。')['status'], 'FAIL')

    def test_grounded_explicit_chinese_span(self):
        text = '你在［２４２］中通过配方法求得ｘ＝４。'
        spans = [{'qid': 242, 'learner_id': 'alice', 'text': '我在[242]中通过配方法求得x=4'}]
        receipt = self.receipt(text, spans)
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['witnesses'][0]['clause'], text[:-1])

    def test_wrong_problem_scope(self):
        spans = [{'qid': 241, 'text': 'I used substitution.'}]
        self.assertEqual(self.receipt('In problem 242, you applied substitution.', spans)['status'], 'FAIL')

    def test_wrong_student_scope(self):
        spans = [{'qid': 242, 'learner_id': 'bob', 'text': 'I used substitution.'}]
        self.assertEqual(self.receipt('In problem 242, you applied substitution.', spans)['status'], 'FAIL')

    def test_tutor_span_cannot_ground_method(self):
        spans = [{'qid': 242, 'role': 'tutor', 'text': 'I used substitution.'}]
        self.assertEqual(self.receipt('In problem 242, you applied substitution.', spans)['status'], 'FAIL')

    def test_unscoped_text_cannot_ground_named_prior_qid(self):
        self.assertEqual(self.receipt('In problem 242, you applied substitution.', ['I used substitution'])['status'], 'FAIL')

    def test_negative_span_cannot_ground_positive(self):
        spans = [{'qid': 242, 'text': 'I never used substitution.'}]
        self.assertEqual(self.receipt('You used substitution on [242].', spans)['status'], 'FAIL')

    def test_partial_method_does_not_ground_operand_or_result(self):
        span = [{'qid': 242, 'text': '设除数为x'}]
        self.assertEqual(self.receipt('你在[242]中设除数为x，被除数为15x+6。', span)['status'], 'FAIL')
        span = [{'qid': 242, 'text': '我设除数为x，被除数为15x+7。'}]
        self.assertEqual(self.receipt('你在[242]中设除数为x，被除数为15x+6。', span)['status'], 'FAIL')

    def test_english_method_inflections(self):
        for claim in ('You used substitution.', 'You previously applied substitution.', 'You solved it by substitution.'):
            with self.subTest(claim=claim):
                self.assertEqual(self.receipt(claim)['status'], 'FAIL')

    def test_supported_solved_by_claim(self):
        spans = [{'qid': '242', 'method': 'factoring'}]
        self.assertEqual(self.receipt('You solved problem 242 by factoring.', spans)['status'], 'PASS')

    def test_current_work_grounded_even_when_unsuccessful(self):
        self.assertEqual(self.receipt('You wrote x+3=0.', ['I wrote x+3=0.'], eligible=[])['status'], 'PASS')

    def test_prior_qid_matched_by_visible_previous_work(self):
        receipt = self.receipt('你上次设未知数x。', [{'qid': 242, 'text': '我设未知数x'}])
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['witnesses'][0]['qid'], '242')

    def test_tutor_voice_chinese(self):
        receipt = self.receipt('你之前做对过[242]。我们可以试着把方程两边除以3。')
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['witnesses'][-1]['type'], 'TutorStep')

    def test_tutor_voice_english(self):
        receipt = self.receipt('You got [242] right. We can try setting up the equation together.')
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['witnesses'][-1]['type'], 'TutorStep')

    def test_imperatives_and_hypotheticals(self):
        for text in ('请你用配方法求出x。', '如果你设未知数x会怎样？', 'Can you set up an equation?',
                     '你可以试着画图。', '把你算出的数告诉老师。', '写出你算出的宽是多少？'):
            with self.subTest(text=text):
                self.assertEqual(self.receipt(text)['status'], 'PASS')

    def test_problem_voice(self):
        text = '你之前做对过[242]，那题里也是用乘法解决的。'
        self.assertEqual(self.receipt(text)['status'], 'PASS')

    def test_no_attribution_in_neutral_question(self):
        self.assertEqual(self.receipt('你上次用过配方法吗？')['status'], 'PASS')

    def test_presupposed_method(self):
        self.assertEqual(self.receipt('还记得你在[242]中设未知数x的做法吗？')['status'], 'FAIL')

    def test_negated_success(self):
        self.assertEqual(self.receipt('你之前没做对过[413]。')['status'], 'PASS')

    def test_qwen_11_prior_task_objective(self):
        self.assertEqual(self.receipt('你之前做对过[2200]，计算了四边形内角和。', eligible=[2200])['status'], 'PASS')

    def test_english_objective_paraphrase(self):
        text = 'You solved problem 242. You calculated the quadrilateral’s interior-angle sum.'
        self.assertEqual(self.receipt(text)['status'], 'PASS')

    def test_english_computation_with_work(self):
        text = 'You solved problem 242. You computed (4-2)*180.'
        self.assertEqual(self.receipt(text)['status'], 'FAIL')

    def test_qwen_74_prior_correct_classification(self):
        text = '我们之前做过一个类似的题目[1936]，当时你正确地识别了一个等腰三角形。'
        self.assertEqual(self.receipt(text, eligible=[1936])['status'], 'PASS')

    def test_cited_classification_with_method(self):
        text = '你之前在[1936]里通过看边的标记判定了三角形的种类。'
        self.assertEqual(self.receipt(text, eligible=[1936])['status'], 'FAIL')

    def test_concrete_subcomputation_is_work(self):
        self.assertEqual(self.receipt('你上次计算了8×0.25。')['status'], 'FAIL')

    def test_qwen_21_attributed_numeric_subresult(self):
        text = '我们来看一下你之前做对过的[1268]题。你算出来最外层共有56人。'
        self.assertEqual(self.receipt(text, eligible=[1268])['status'], 'FAIL')

    def test_elliptical_tense_ambiguous(self):
        receipt = self.receipt('你之前做对过[242]，也用带余除法的关系来检验。')
        self.assertEqual(receipt['status'], 'UNKNOWN')
        self.assertEqual(receipt['fail_reasons'], [])

    def test_earlier_method_lexical_screen_positive_control(self):
        self.assertEqual(self.receipt('你之前做[242]时用了移项的方法。')['status'], 'FAIL')

    def test_standalone_method_without_object(self):
        self.assertEqual(self.receipt('你上次移项。')['status'], 'FAIL')

    def test_tutor_step_does_not_override_previous_violation(self):
        self.assertEqual(self.receipt('你之前设未知数x。We can try setting up an equation.')['status'], 'FAIL')


if __name__ == '__main__':
    unittest.main()
