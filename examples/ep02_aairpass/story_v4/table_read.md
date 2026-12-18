# Table read

Ordinal attention (1 = leaves, 5 = can't leave) per 15-second window, read with no lookahead. Not a retention percentage.

Readers: Dana@deepseek, Dana@openai, Dana@google, Marcus@deepseek, Marcus@openai, Marcus@google, Priya@deepseek, Priya@openai, Priya@google, Tom@deepseek, Tom@openai, Tom@google

| Window | Time | Mean | Exits | Text |
|---|---|---|---|---|
| 1 | 0:00 | 4.75 ########## |  | Steven Rothstein bought first class on American Airlines for the rest of his life. He boug... |
| 2 | 0:15 | 4.25 ######## | SLOW | Rothstein is at O'Hare on the thirteenth of December, two thousand and eight, checking in ... |
| 3 | 0:33 | 4.33 ######### | SEEN_IT | That day, the airline that sold him forever takes it back, with a letter. The letter's rea... |
| 4 | 0:50 | 4.08 ######## | TEMPLATE | The letter rests on his contract, on a paragraph numbered twelve. Three words in that para... |
| 5 | 1:06 | 3.92 ######## | SEEN_IT, SLOW, TEMPLATE | Hold on to that name. But there is a stranger question underneath all of it. Why would an ... |
| 6 | 1:21 | 3.50 ####### | SLOW, TEMPLATE | Start with who was eager enough to sell it. Set the two halves of this deal on a scale. On... |
| 7 | 1:39 | 3.25 ###### | DOUBT, SEEN_IT, SLOW | American agreed to carry that. Forever. It is a beautiful arrangement, right up until some... |
| 8 | 1:56 | 3.58 ####### | NUMBER_FOG, SEEN_IT, SLOW | It had a new president, Robert Crandall, one year into the job, and Crandall wanted to exp... |
| 9 | 2:19 | 3.50 ####### | DOUBT, SEEN_IT | Across the year it averaged just under nineteen. So American did not borrow from a bank; i... |
| 10 | 2:34 | 3.33 ####### | NUMBER_FOG, SEEN_IT, SLOW | A companion could come along for a hundred and fifty thousand more. This is the product St... |
| 11 | 2:54 | 3.42 ####### | DOUBT, NUMBER_FOG, SEEN_IT, TEMPLATE | Borrow the price of a pass at about nineteen percent, and the interest runs to roughly for... |
| 12 | 3:14 | 3.08 ###### | DOUBT, NUMBER_FOG, SEEN_IT, SLOW, TEMPLATE | That is why an airline sells forever. Keep the year in mind, too. The pass was not the onl... |
| 13 | 3:31 | 3.58 ####### | DOUBT, SEEN_IT, SLOW | Crandall gave that guess to the Los Angeles Times, years later. "We thought originally it ... |
| 14 | 3:47 | 3.75 ######## | SEEN_IT, SLOW, TEMPLATE | Crandall went on. "It soon became apparent that the public was smarter than we were." Smar... |
| 15 | 4:07 | 3.92 ######## | SEEN_IT, SLOW | So Steven Rothstein, working in investment banking in nineteen eighty-seven, bought one. T... |
| 16 | 4:23 | 4.17 ######## | SEEN_IT | The pass, he said, "kind of took hold of me." So he flew: more than thirty million miles b... |
| 17 | 4:38 | 3.58 ####### | CONFUSED, DOUBT, SEEN_IT, TEMPLATE | And the flights he took for nothing earned him frequent-flier miles. Every one of those mi... |
| 18 | 4:58 | 3.17 ###### | DOUBT, NUMBER_FOG, SEEN_IT, SLOW | The prime rate, in nineteen ninety-three, averaged six percent. Borrowed at that rate, the... |
| 19 | 5:17 | 3.67 ####### | SEEN_IT, SLOW | The pass with a companion went to six hundred thousand dollars, and by the early nineties ... |
| 20 | 5:36 | 3.42 ####### | DOUBT, SEEN_IT, SLOW, TEMPLATE | American could not buy the promise back. It could only read it. Which left the paragraph w... |
| 21 | 5:52 | 4.08 ######## | SEEN_IT | What it found was not the flying. So American's revenue integrity unit, led by Bridget Cad... |
| 22 | 6:12 | 4.08 ######## | SEEN_IT | American's estimate was nearly three times what each man had paid: more than three hundred... |
| 23 | 6:30 | 3.58 ####### | SEEN_IT, SLOW | So far, the file said what everyone expected it to say. A man bought unlimited travel and ... |
| 24 | 6:46 | 4.58 ######### | SEEN_IT | Almost every booking was for two seats. He cancelled a few. Two thousand five hundred and ... |
| 25 | 7:05 | 4.17 ######## | SEEN_IT | Rothstein later admitted, at his deposition, to reserving companion seats under names like... |
| 26 | 7:20 | 3.83 ######## | DOUBT, SEEN_IT, SLOW | His turn comes first. From American's side, this was no longer a man flying too much. The ... |
| 27 | 7:36 | 3.92 ######## | DOUBT, SEEN_IT, TEMPLATE | On the other side was the thing Rothstein had bought: a second seat beside him, on every f... |
| 28 | 7:55 | 4.00 ######## | DOUBT, SEEN_IT, SLOW | American had warned Rothstein once already. By the court's account, the airline told him t... |
| 29 | 8:13 | 4.42 ######### | SEEN_IT | So read the paragraph. Number twelve, headed Fraudulent Usage. "If American determines tha... |
| 30 | 8:29 | 4.33 ######### | SEEN_IT | Not proves. Determines. "Holder will thereupon forfeit all rights to the AAirpass, without... |
| 31 | 8:44 | 4.17 ######## | SEEN_IT | Jacques Vroom is checking in at London Heathrow on the thirtieth of July, two thousand and... |
| 32 | 9:02 | 3.83 ######## | SEEN_IT, SLOW | Only one of those accounts belonged to the party doing the determining. So the same paragr... |
| 33 | 9:20 | 4.17 ######## | SEEN_IT | Forever ends on the say-so of the company that sold it. So Rothstein sued, for breach of c... |
| 34 | 9:38 | 4.25 ######## | SEEN_IT | Rothstein filed his suit in two thousand and nine, and the reported claim was seven millio... |
| 35 | 9:59 | 3.75 ######## | DOUBT, SEEN_IT | By the ruling as reported, paragraph twelve let American end the pass for conduct that Ame... |
| 36 | 10:15 | 3.42 ####### | DOUBT, SEEN_IT, SLOW | American even had claims of its own still pending against Rothstein: counterclaims, saying... |
| 37 | 10:31 | 4.25 ######## | SEEN_IT, TEMPLATE | American sold forever, in nineteen eighty-one, because it wanted cash. American and its pa... |
| 38 | 10:50 | 3.75 ######## | DOUBT, SEEN_IT | The airline that had beaten Steven Rothstein was now the debtor. So everything froze. The ... |
| 39 | 11:07 | 3.58 ####### | SEEN_IT, SLOW, TEMPLATE | American's claims against Rothstein were never decided. Its civil suit against Jacques Vro... |
| 40 | 11:23 | 3.17 ###### | SEEN_IT, SLOW, TEMPLATE, TONE | American made another promise in nineteen eighty-one, to far more people than a few men in... |
| 41 | 11:43 | 3.67 ####### | SEEN_IT, SLOW | The other promise from that year runs on a different sentence, in a document American stil... |
| 42 | 12:01 | 3.92 ######## | SEEN_IT, SLOW | "we reserve the right to change the terms of the AAdvantage program at any time and withou... |
| 43 | 12:16 | 3.58 ####### | SEEN_IT, SLOW, TEMPLATE | The miles a pass holder earned on every free flight sit under that sentence, not under par... |
| 44 | 12:31 | 3.67 ####### | SEEN_IT, SLOW | Paragraph twelve, at least, needed American to determine a fraud. This sentence needs noth... |
| 45 | 12:48 | 3.92 ######## | SEEN_IT, SLOW | That March, American borrowed ten billion dollars against it, through a newly formed compa... |
| 46 | 13:07 | 3.50 ####### | DOUBT, NO_QUESTION, SEEN_IT, SLOW | Nobody lends ten billion dollars against at any time and without notice. So what were the ... |

## Loop-recall probes
- 2:54: 1/12 readers named the central question
- 5:52: 0/12 readers named the central question
- 13:16: 2/12 readers named the central question

## Best lines (protected from edits)
- That meant a second seat beside him on every flight, for whoever he brought along.
- Three words do the work: if American determines.
- Only one of those accounts belonged to the party doing the determining.
- But a court does not rule on irony; it rules on text.
- She granted American summary judgment on the contract claim: a win on the papers, with no trial.
