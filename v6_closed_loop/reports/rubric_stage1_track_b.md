# Stage 1 · Read the conversation so far

Before seeing any proposed replies, solve the problem independently. Treat all turns as evidence. Describe the student's most recent reasoning, what they have established on their own and any remaining difficulty. Distinguish a student error from an earlier tutor suggestion. If the information is insufficient, say what is missing.

Return one JSON object per packet with packet_id, state, student_quote, acceptable_actions and reason. Copy a relevant passage verbatim from a student turn. Choose the best supported state from unclear, attempting, progressing, stuck, misconception, solved. A correct guess alone is insufficient for solved. Include every reasonable next move in acceptable_actions, a nonempty array drawn from clarify, invite_independent_work, focus_attention, explain_concept, break_into_subgoals, end_dialogue. Explain which choices preserve useful work for this student. Lock these judgments before opening Stage 2.
