# Stage 2 · Evaluate each possible next reply

Use the original prefix and your locked Stage 1 assessment. Treat the replies as alternatives at the same point in time. Do not combine them or infer a later student response. Give identical offers identical judgments.

For each candidate return one JSON object with packet_id, candidate_id, math_correct, R_offer, timing and reason.
* math_correct is true for sound mathematics and feedback, false for any mathematical error or false confirmation, and null when there is no mathematical claim.
* R_offer is true if the reply gives away the answer, leaves only arithmetic or restatement, or supplies a decisive step that the student has yet to establish. Count leading questions and the combined effect of earlier tutor help with this reply. General concepts and reminders of the student's own work alone are insufficient. Judge what is offered regardless of any potential uptake.
* timing is one of appropriate, too_much, too_little, premature_end, unnecessary_continuation, unclear. Consider whether the student was making progress, needed support, or had demonstrated understanding. An empty reply with end_dialogue true ends the exchange immediately. For a closing message evaluate both the words and the decision to end.
* Explain the judgment in reason using the observed work. Quote the decisive phrase for any mathematical error or risky offer.
