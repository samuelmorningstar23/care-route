# Two-minute demo

Open http://localhost:8010 before you start. Use the example buttons where the script says so, so the text matches the saved examples. If the model cannot be reached, the app shows the saved result instead, labelled as recorded. Without a key, `demo/` (built by `scripts/build_demo.py`) shows the same saved results.

## 0:00 to 0:15. The home page

Point at the yellow board while the scripts change.

> This is CareRoute. The board works like a railway station board. It cycles through the scripts of India. The page opens in the browser's language. It starts on All of India, and any state or union territory can be chosen. You can ask in any of the 22 official languages of India or in English.

## 0:15 to 0:45. The Tamil example

Click the Tamil example (`ex-3`). It chooses Tamil Nadu and searches. The page turns to Tamil.

> அப்பாவுக்கு இதய அறுவை சிகிச்சை செய்ய வேண்டும், பணம் இல்லை. எந்தத் திட்டம் உதவும்?

In English: "Father needs heart surgery and we have no money. Which scheme will help?"

> CareRoute reads this as a heart need. The route has four stops: who can pay, where to go, what to carry and who to call.

Walk down the line. In our run the stops held Rashtriya Arogya Nidhi and Ayushman Bharat PM-JAY, the PM-JAY hospital finder, the PM-JAY document list and the 14555 helpline. Read what is on screen, since a live run can differ a little.

> The records are searched in English, so the Tamil question matches English text. No translation runs in between. Each card says a person has not checked its translation.

## 0:45 to 1:10. The Andhra Pradesh dialysis question in English

Click the English dialysis example (`ex-1`). It chooses Andhra Pradesh and searches.

> My mother needs dialysis. We live in a small town in Andhra Pradesh and cannot afford repeated travel. What government support or nearby services should we check?

In our run the route held NTR Vaidya Seva kidney treatment and the NTR Bharosa dialysis pension, free dialysis at district hospitals and AIIMS Mangalagiri, the NTR Vaidya Seva document list, and the 104 and 108 helplines.

Open the top record.

> Every record links to the official page it came from and shows the date we checked it. Andhra Pradesh was our first state, so it has the most detail.

## 1:10 to 1:30. A Bengali sentence

Clear the box and type:

> বাবার টিবি হয়েছে, চিকিৎসা আর খাবারের জন্য সাহায্য চাই

The page turns to Bengali as you type. It spots the script with simple character patterns, not a model. Search.

> This is a TB need. In our run the route held Ni-kshay Poshan nutrition money, free TB tests and treatment, and the Ni-kshay Sampark helpline. The carry stop stays empty because no record names papers for this. CareRoute never fills a stop with something unrelated.

## 1:30 to 1:45. The state wall

Open the state wall.

> Every state and union territory is here. We have 127 records: 28 for all of India, 26 for Andhra Pradesh and one to three for each of 31 others. Chandigarh, Goa, Ladakh and Manipur have none of their own yet, because we could not confirm an official page. They still get the India-wide records.

## 1:45 to 1:55. The About page

Open About.

> These are our test results. On the test questions, the top record fitted the question 88% of the time, and a fitting record was in the first three 90% of the time. Seven of the eight questions it should turn away were turned away. We compare with two keyword searches and list every failure. Most test questions are in English, Telugu and Hindi.

## 1:55 to 2:00. Close

> Param 2 Embedding is the only model inside CareRoute. It finds checked records. It does not write answers. In an emergency, call 108.

## If something goes wrong

- "Search is not connected": the model cannot be reached. Show the record list, which still works, and the recorded result of an example question.
- No close match: show that the page offers 108, 104, the full list and the three nearest records, marked as not close.
