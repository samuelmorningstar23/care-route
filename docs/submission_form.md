# Submission form text

Paste one block per field. The form can be sent only once.

## Project name

CareRoute

## Use case

A family is told their mother needs dialysis. They live in a small town and cannot afford to travel every week. Which scheme pays? Which hospital offers it? What papers do they bring, and who do they call? The answers sit on different government sites, often in a language the family did not ask in. In a study near Patna, 78.9% of eligible participants had heard of PM-JAY and 1.3% had used it (Prasad and others, Cureus 2023; the paper does not say how many needed hospital care). Knowing a scheme's name is not the same as knowing what to do with it.

Example: a family in Tamil Nadu types in Tamil, "அப்பாவுக்கு இதய அறுவை சிகிச்சை செய்ய வேண்டும், பணம் இல்லை. எந்தத் திட்டம் உதவும்?" (Father needs a heart operation and we have no money. Which scheme will help?). The page turns to Tamil and shows the route.

## What it does

You describe a health need in any of 22 Indian languages or English. CareRoute uses Param 2 Embedding to match it with records checked against official pages, for the whole country and for your state, and lays them out as four stops: who can pay, where to go, what to carry, who to call. Every record shows its official source and the date it was checked. For general health and hospital questions it also shows passages from official documents, word for word, with the source. It does not write answers.

## Who it is for

Patients and families across India, above all those who do not know a scheme's name or are more at home in their own language than in English. Also the people who help them: ASHA workers, hospital help desks and relatives in another town.

## Future plans / vision

Native speakers check the text in every language. Every state gets the detail Andhra Pradesh has now, down to district hospitals and document lists. Records are rechecked against their sources on a schedule. We test the route with families and hospital help desks, starting with one hospital, and use the yes and no answers to fix what does not help. Later, a phone line version for people who cannot read.

## Languages tested

<!-- languages:start -->
All 22 and English. Each was tested end to end on the live model with the same six questions. In 21 of 23 languages the right record came first for at least four of the five health questions (Assamese, Bengali, Bodo, Dogri, English, Gujarati, Hindi, Kannada, Konkani, Maithili, Malayalam, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, Urdu). Still weak: Kashmiri (2 of 5), Manipuri (0 of 5).
<!-- languages:end -->

## Links

- GitHub repository: https://github.com/samuelmorningstar23/care-route
- Live demo: optional. Add the link only if the demo page is published
- Presentation: `extra/careroute_slides.pptx` in the repository

## Only you can fill these

API key used, solo or team and team name, Techfest Team ID and Competition ID, full names of all members as they should appear on certificates (at most two people), team lead's email and phone, team background, in person or online, and age. Read the declaration before you tick it.
