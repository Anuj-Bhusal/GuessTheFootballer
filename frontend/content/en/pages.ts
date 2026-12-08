import type { PageContent, PageKey } from "@/content/types";

// English copy for every public, indexable page. Each page has its own focus so the pages
// complement rather than duplicate each other:
//   home          → overview of the whole game
//   howToPlay     → the complete rules (canonical reference)
//   daily         → the daily mode: difficulties, scoring, streaks, daily tips
//   guessingGame  → the clue system and how to get better at guessing footballers
//   multiplayer   → quick match with strangers
//   privateRooms  → hosting a game for friends
// {operator} in legal text is replaced with the configured site operator.

export const pages: Record<PageKey, PageContent> = {
  home: {
    path: "/",
    label: "Home",
    meta: {
      title: "Guess the Footballer – Free Daily Football Guessing Game",
      description:
        "Think you know football? Guess legendary and current footballers, test your football knowledge, and challenge friends in multiplayer guessing games.",
    },
    eyebrow: "New mystery footballer every day",
    h1: "Who's the footballer?",
    intro:
      "Guess today's hidden player and see how close you are: nationality, position, clubs, leagues, era and honours. Or challenge up to four friends to unmask each other's secret footballers in real time.",
    ctas: [
      { label: "Play today's daily", href: "/daily" },
      { label: "Play with friends", href: "/play", variant: "secondary" },
    ],
    sections: [
      {
        id: "modes",
        heading: "Three ways to play",
        blocks: [
          {
            type: "cards",
            items: [
              {
                title: "Daily challenge",
                text: "One hidden footballer per difficulty, every day. Each guess shows a rank, a temperature and the reasons behind it. [Daily footballer quiz](/daily-footballer-quiz)",
              },
              {
                title: "Quick match",
                text: "Join the queue and get matched with 2–5 players. Everyone picks a secret footballer for someone else. [Multiplayer football game](/multiplayer-football-game)",
              },
              {
                title: "Private room",
                text: "Create a room, share the code or invite link, and play the same live game with your friends. [Private football game rooms](/private-football-game)",
              },
            ],
          },
        ],
      },
      {
        id: "multiplayer",
        heading: "How multiplayer works",
        blocks: [
          {
            type: "steps",
            items: [
              { title: "Shuffle", text: "The server secretly decides who picks for whom. Nobody picks for themselves." },
              { title: "Pick", text: "Choose a footballer for your target, with a fact sheet to help you answer their questions." },
              { title: "Ask", text: "Take turns asking yes / no questions. Answers come from the data, and missing data is Unknown, never No." },
              { title: "Guess", text: "Name your footballer within three final guesses. Fewer questions mean more points." },
            ],
          },
        ],
      },
      {
        id: "fair",
        heading: "Fair by design",
        blocks: [
          {
            type: "cards",
            items: [
              { title: "Your answer stays hidden", text: "The identity of the footballer you are guessing is never sent to your device until the game ends." },
              { title: "Unknown means unknown", text: "When the data does not cover a fact, the answer is “Unknown”. A gap is never treated as a No." },
              { title: "Honest matches", text: "Turn timers, duplicate-safe actions and server-side checks keep every game fair." },
            ],
          },
        ],
      },
    ],
    related: ["howToPlay", "guessingGame", "daily"],
    gameSchema: { playModes: ["SinglePlayer", "MultiPlayer"] },
  },

  howToPlay: {
    path: "/how-to-play",
    label: "How to play",
    meta: {
      title: "How to Play Guess the Footballer – Rules, Hints & Scoring",
      description:
        "The complete rules of Guess the Footballer: how daily guesses are ranked, what the colour-coded hints mean, how multiplayer turns work and how points are scored.",
    },
    eyebrow: "Rules",
    h1: "How to play Guess the Footballer",
    intro:
      "Two ways to play, one football brain required. This page is the complete rulebook for the daily challenge and for multiplayer games.",
    ctas: [
      { label: "Play the daily", href: "/daily" },
      { label: "Play multiplayer", href: "/play", variant: "secondary" },
    ],
    sections: [
      {
        id: "daily",
        heading: "Daily challenge rules",
        blocks: [
          {
            type: "p",
            text: "Each day there is one hidden footballer for each difficulty. Search for any footballer by name and submit them as a guess. Every guess is ranked against the hidden player: **rank 1 is the answer itself**, and the lower your rank, the closer you are.",
          },
          {
            type: "table",
            caption: "Daily difficulty levels",
            head: ["Difficulty", "Guesses", "Hints after each guess"],
            rows: [
              ["Easy", "25", "Match / close / different for every attribute, plus what the two footballers share"],
              ["Normal", "20", "Match / close / different, plus whether the answer played earlier or later"],
              ["Hard", "15", "Only the rank and the temperature"],
            ],
          },
        ],
      },
      {
        id: "temperature",
        heading: "What the temperature means",
        blocks: [
          {
            type: "table",
            caption: "Temperature levels",
            head: ["Temperature", "Rank"],
            rows: [
              ["Correct", "Rank 1: you found the footballer"],
              ["On fire", "Top 10 most similar footballers"],
              ["Hot", "Top 50, or the top 3% of the pool if that is larger"],
              ["Warm", "Top 150, or the top 15% of the pool if that is larger"],
              ["Cool", "In the more similar half of the pool"],
              ["Cold", "In the less similar half of the pool"],
            ],
          },
        ],
      },
      {
        id: "attributes",
        heading: "What is compared",
        blocks: [
          {
            type: "list",
            items: [
              "**Position**: the same position, or the same area of the pitch.",
              "**Nationality**: shared sporting nationality, meaning who a player represents rather than where they were born.",
              "**Continent**: nationalities from the same continent.",
              "**Leagues and clubs**: overlap in the leagues and clubs both footballers played for.",
              "**Era**: how much the two careers overlap in time.",
              "**National team**: whether both represented the same senior national team.",
              "**Honours**: shared individual awards.",
            ],
          },
          {
            type: "note",
            text: "When the data does not cover an attribute for one of the footballers, that attribute is shown as **unknown**. It is never counted as a difference.",
          },
        ],
      },
      {
        id: "daily-scoring",
        heading: "Daily scoring and streaks",
        blocks: [
          {
            type: "p",
            text: "A win is worth 1,000 points, minus 40 for every guess after the first (never less than 100). The result is multiplied by 1 on Easy, 1.5 on Normal and 2 on Hard. Your streak counts consecutive days on which you solved at least one difficulty.",
          },
        ],
      },
      {
        id: "multiplayer",
        heading: "Multiplayer rules",
        blocks: [
          {
            type: "steps",
            items: [
              {
                title: "Secret assignment",
                text: "The server shuffles the players so that everyone picks a footballer for someone else, and nobody picks for themselves. You see the fact sheet of the footballer you picked, so you can answer questions about them.",
              },
              {
                title: "Take turns asking",
                text: "On your turn, ask one question about your own hidden footballer. Structured questions about nationality, clubs, leagues, position, era, awards and more are answered instantly from the data. Questions in your own words are answered Yes, No or Unknown by the player who picked your footballer.",
              },
              {
                title: "Make a final guess",
                text: "Instead of asking, you can name your footballer. You have three final guesses; use them all without success and you are out of the running for that game.",
              },
              {
                title: "Scoring",
                text: "Solving scores 1,000 points, minus 30 per question asked and 100 per wrong guess (never less than 100), plus a bonus for the first three players to solve: +300, +200 and +100.",
              },
            ],
          },
          {
            type: "p",
            text: "Turns are timed. Miss three turns in a row and you forfeit the game. If you leave, the game carries on for everyone else.",
          },
        ],
      },
    ],
    faq: [
      {
        question: "Do I need an account to play?",
        answer: "No. Every mode works straight away as a guest: you get a name like “Zidane #48213”. A free account (e-mail or Google) is only needed to save your daily streak and to appear on the leaderboards, and creating one keeps everything you played as a guest.",
      },
      {
        question: "Why is an attribute marked “unknown”?",
        answer: "Our football data does not cover every fact for every player. Instead of guessing, the game marks the attribute as unknown, so a gap in the data never counts against you.",
      },
    ],
    related: ["daily", "multiplayer", "guessingGame"],
  },

  daily: {
    path: "/daily-footballer-quiz",
    label: "Daily footballer quiz",
    meta: {
      title: "Daily Footballer Quiz – A New Mystery Player Every Day",
      description:
        "Play the daily footballer quiz: one hidden player per difficulty, every day. Each guess is ranked by similarity, so you can close in from clues and build a streak.",
    },
    eyebrow: "Daily challenge",
    h1: "The daily footballer quiz",
    intro:
      "Every day a new mystery footballer is hidden at each of three difficulty levels. You have a limited number of guesses, and every guess tells you how close you are, so each wrong answer is still a useful clue.",
    ctas: [{ label: "Play today's puzzles", href: "/daily" }],
    sections: [
      {
        id: "round",
        heading: "How a daily round works",
        blocks: [
          {
            type: "steps",
            items: [
              { title: "Choose a difficulty", text: "Easy, Normal or Hard. Each has its own hidden footballer, so you can play all three." },
              { title: "Guess anyone", text: "Type a footballer's name and pick them from the suggestions. Any footballer in our database is a valid guess." },
              { title: "Read the rank", text: "Your guess is ranked by similarity to the answer. Rank 1 is the answer; a rank of 5 means only four footballers are more similar." },
              { title: "Narrow it down", text: "Use the temperature and the attribute hints to choose a closer guess, until you find the footballer or run out of guesses." },
            ],
          },
        ],
      },
      {
        id: "levels",
        heading: "Pick your level",
        blocks: [
          {
            type: "cards",
            items: [
              { title: "Easy", text: "Well-known players of the modern game, 25 guesses and the most detailed hints, including what your guess has in common with the answer." },
              { title: "Normal", text: "A wider pool of footballers and 20 guesses. Hints show which attributes match, which are close, and whether the answer played earlier or later." },
              { title: "Hard", text: "Deep cuts and 15 guesses. You only see the rank and the temperature, so every guess has to count." },
            ],
          },
        ],
      },
      {
        id: "streaks",
        heading: "Points and streaks",
        blocks: [
          {
            type: "p",
            text: "Solve the puzzle in fewer guesses for more points; harder levels are worth up to double. Solve at least one difficulty each day to keep your streak going, and compare your form on the leaderboards. The full scoring rules are on the [how to play](/how-to-play#daily-scoring) page.",
          },
          {
            type: "p",
            text: "Answers aren't normally repeated for at least three months, so knowing yesterday's footballer won't help you today. Once a puzzle is over, its answer appears in your results history.",
          },
        ],
      },
      {
        id: "tips",
        heading: "Tips for the daily puzzle",
        blocks: [
          {
            type: "list",
            items: [
              "Open with a famous player from a major league. Their rank gives you a quick sense of whether the answer is a star or a cult hero.",
              "Change one thing at a time: keep the nationality and switch position, or keep the league and switch era. The hints then tell you which change helped.",
              "On Normal, follow the era arrow. It shows whether the answer's career came earlier or later than your guess.",
              "On Hard, watch how the rank moves between guesses. A big jump means your last change was in the right direction.",
            ],
          },
        ],
      },
    ],
    faq: [
      {
        question: "When does the daily footballer change?",
        answer: "Once a day. The countdown on the daily page shows exactly when the next footballers arrive.",
      },
      {
        question: "Can I play previous days?",
        answer: "No. Each puzzle can only be played on its own day, but you can see past answers in your results history.",
      },
      {
        question: "Is the daily quiz free?",
        answer: "Yes. All three difficulties are free every day and you can play them as a guest. Sign in (e-mail or Google) to save your streak.",
      },
    ],
    related: ["howToPlay", "guessingGame", "multiplayer"],
    gameSchema: { playModes: ["SinglePlayer"] },
  },

  guessingGame: {
    path: "/football-guessing-game",
    label: "Football guessing game",
    meta: {
      title: "Football Guessing Game – Guess the Player from Clues",
      description:
        "A free online football guessing game. Work out the mystery footballer from nationality, position, clubs, leagues and era, plus tips to sharpen your knowledge.",
    },
    eyebrow: "Football quiz",
    h1: "A football guessing game built on clues",
    intro:
      "Most football quizzes ask you a question and wait for the answer. Guess the Footballer works the other way round: you start with nothing and reason your way to a mystery player, one clue at a time.",
    ctas: [
      { label: "Try the daily quiz", href: "/daily" },
      { label: "Play a live game", href: "/play", variant: "secondary" },
    ],
    sections: [
      {
        id: "clues",
        heading: "The clues you work with",
        blocks: [
          {
            type: "p",
            text: "Whether you guess solo or ask questions against friends, every clue comes from the same footballer profiles:",
          },
          {
            type: "cards",
            items: [
              { title: "Identity", text: "Sporting nationality, continent and confederation, country and year of birth, height and stronger foot." },
              { title: "Position", text: "Position group, from goalkeeper to forward, and specific roles such as full-back or attacking midfielder." },
              { title: "Career", text: "Clubs and leagues played in, the countries they played club football in, and the decades they were active." },
              { title: "International & honours", text: "Senior national team appearances and individual awards." },
            ],
          },
        ],
      },
      {
        id: "yes-no",
        heading: "Yes, No… and Unknown",
        blocks: [
          {
            type: "p",
            text: "In multiplayer, questions get one of three answers. **Yes** and **No** are only given when the data supports them. If the records don't cover something, for example a club history with gaps, the answer is **Unknown**. That keeps the game honest: you never rule out the right footballer because of missing information.",
          },
        ],
      },
      {
        id: "strategy",
        heading: "Strategy: how to find the player faster",
        blocks: [
          {
            type: "list",
            items: [
              "**Split the field in half.** Early on, ask questions that rule out about half of the possibilities: the position group, the continent, or whether the player is still active.",
              "**Go from broad to narrow.** Pin down the league before the club, and the decade before the exact birth year.",
              "**Use eras to cut the list.** Knowing whether a player was active in the 2000s or the 2010s removes whole generations at once.",
              "**Save final guesses.** A wrong guess costs points, so guess when you have one or two candidates left, not ten.",
            ],
          },
        ],
      },
      {
        id: "knowledge",
        heading: "Tips for improving your football knowledge",
        blocks: [
          {
            type: "list",
            items: [
              "Follow more than one league. Squads in other countries are where the hardest puzzles hide.",
              "Learn national team pools, not just stars. Squad players with plenty of caps come up more often than you'd think.",
              "Track careers, not just current clubs. Loans and early moves are often the clue that cracks a puzzle.",
              "Read up on award winners across the years. Individual honours are a strong hint once a round gets close.",
              "Play every day. The daily puzzle is short practice, and the hints teach you how footballers relate to each other.",
            ],
          },
        ],
      },
      {
        id: "soccer",
        heading: "Football or soccer: the same game",
        blocks: [
          {
            type: "p",
            text: "Whether you call it football or soccer, the puzzle is the same: guess the soccer player from the clues. Footballers come from leagues and national teams around the world.",
          },
        ],
      },
    ],
    faq: [
      {
        question: "Is this a trivia quiz with multiple-choice answers?",
        answer: "No. There are no answer options to pick from. You can guess any footballer, and each guess or question gives you information that leads to the answer.",
      },
      {
        question: "Can I browse the list of footballers?",
        answer: "No. To keep the game fair there is no player directory. Suggestions appear only as you type a name.",
      },
      {
        question: "Where does the football data come from?",
        answer: "From Wikidata and Wikipedia. See the about page for how the data is collected and how gaps are handled.",
      },
    ],
    related: ["daily", "howToPlay", "about"],
    gameSchema: { playModes: ["SinglePlayer", "MultiPlayer"] },
  },

  multiplayer: {
    path: "/multiplayer-football-game",
    label: "Multiplayer football game",
    meta: {
      title: "Multiplayer Football Game – Live Guessing for 2–5 Players",
      description:
        "Join a live multiplayer football guessing game. Get matched with 2–5 players, pick a secret footballer for an opponent and race to unmask your own with yes/no questions.",
    },
    eyebrow: "Multiplayer",
    h1: "A live multiplayer football game",
    intro:
      "Quick match puts you in a real-time game with up to four other football fans. Everyone has a mystery footballer chosen by someone else, and everyone is racing to name theirs first.",
    ctas: [{ label: "Find a match", href: "/play" }],
    sections: [
      {
        id: "matchmaking",
        heading: "Matchmaking in seconds",
        blocks: [
          {
            type: "p",
            text: "Press **Find a match** and you join the queue. As soon as five players are waiting, the game starts. If the queue is quieter, a smaller game of two to four players starts after a short wait, so you're never stuck in the lobby.",
          },
        ],
      },
      {
        id: "round",
        heading: "Inside a match",
        blocks: [
          {
            type: "steps",
            items: [
              { title: "Get your mission", text: "You're secretly given another player as your target and choose a footballer for them. Pick someone fair: you'll be answering their questions." },
              { title: "Your turn", text: "Ask a structured question, ask in your own words, or take a final guess. Structured questions are answered instantly from the data." },
              { title: "Their turn", text: "When someone asks you about the footballer you picked, answer Yes, No or Unknown from the fact sheet on your screen." },
              { title: "Full time", text: "The game ends when everyone has solved, run out of guesses or left. The results reveal every footballer and who picked them." },
            ],
          },
        ],
      },
      {
        id: "points",
        heading: "Winning",
        blocks: [
          {
            type: "p",
            text: "The fastest, sharpest detective wins. You score more for solving with fewer questions and fewer wrong guesses, and the first three players to solve earn a bonus. Multiplayer wins and points count towards your profile and the [leaderboards](/leaderboard).",
          },
        ],
      },
      {
        id: "etiquette",
        heading: "Good sportsmanship",
        blocks: [
          {
            type: "list",
            items: [
              "Answer honestly. If the fact sheet doesn't cover a question, Unknown is the fair answer.",
              "Other players can see your footballer while you guess, so don't spoil theirs either.",
              "Stay for the whole game. If you miss three turns in a row, you forfeit.",
            ],
          },
        ],
      },
    ],
    faq: [
      {
        question: "How many players are in a match?",
        answer: "Between two and five. A full game of five starts immediately; smaller games start after a short wait.",
      },
      {
        question: "What happens if a player leaves?",
        answer: "The game carries on for everyone else. Questions that player would have answered are handled automatically.",
      },
      {
        question: "Can I play with people I know?",
        answer: "Yes. Create a private room and share the code or invite link with your friends.",
      },
    ],
    related: ["privateRooms", "howToPlay", "guessingGame"],
    gameSchema: { playModes: ["MultiPlayer"] },
  },

  privateRooms: {
    path: "/private-football-game",
    label: "Private game rooms",
    meta: {
      title: "Private Football Quiz Rooms – Play with Friends",
      description:
        "Create a private football game room, share a code or invite link with up to four friends, and play a real-time footballer guessing game together. Free to play.",
    },
    eyebrow: "Private rooms",
    h1: "Host a private football game for your friends",
    intro:
      "Group chat arguing about who knows more football? Settle it. Private rooms use the same live guessing game as quick match, but only people you invite can join.",
    ctas: [{ label: "Create a room", href: "/play#rooms" }],
    sections: [
      {
        id: "setup",
        heading: "Set up in under a minute",
        blocks: [
          {
            type: "steps",
            items: [
              { title: "Create a room", text: "Choose how many players the room is for, from two to five." },
              { title: "Invite friends", text: "Share the six-character room code or copy the invite link. Friends join in one click, no sign-up needed." },
              { title: "Ready up", text: "Each player marks themselves ready. You can resize the room or remove a player while you wait." },
              { title: "Kick off", text: "As the host, start the game once everyone is ready. After full time, the room returns to the lobby for a rematch." },
            ],
          },
        ],
      },
      {
        id: "ideas",
        heading: "Ideas for your game night",
        blocks: [
          {
            type: "list",
            items: [
              "Run a best-of-three and keep the scores from each game's results screen.",
              "Agree on a theme before you pick, such as players from one league or one decade, to make it a specialist round.",
              "Mix experts and casual fans. Structured questions give everyone a fair route to the answer.",
            ],
          },
        ],
      },
      {
        id: "privacy",
        heading: "Private means private",
        blocks: [
          {
            type: "p",
            text: "Room codes are random, and joining requires the code or invite link. Rooms that sit idle close automatically, and there is no public list of rooms to browse.",
          },
        ],
      },
    ],
    faq: [
      {
        question: "Do my friends need an account?",
        answer: "No. Anyone with the link or code can join as a guest. Signing in (e-mail or Google) is optional and keeps your results on the leaderboards.",
      },
      {
        question: "How long does a room stay open?",
        answer: "As long as it's in use. Rooms that sit idle for about an hour close automatically.",
      },
      {
        question: "Are the rules different from quick match?",
        answer: "No. Private rooms and quick match share exactly the same game, so practice in one counts in the other.",
      },
    ],
    related: ["multiplayer", "howToPlay", "daily"],
    gameSchema: { playModes: ["MultiPlayer"] },
  },

  about: {
    path: "/about",
    label: "About",
    meta: {
      title: "About Guess the Footballer – The Game and Its Football Data",
      description:
        "What Guess the Footballer is, where its football data comes from, and how the game handles gaps in the data to stay fair and accurate.",
    },
    eyebrow: "About",
    h1: "About Guess the Footballer",
    intro:
      "Guess the Footballer is a free, fan-made game for people who love football: a daily puzzle to keep your streak alive, and a live multiplayer mode for settling arguments with friends.",
    sections: [
      {
        id: "idea",
        heading: "The idea",
        blocks: [
          {
            type: "p",
            text: "Instead of multiple-choice trivia, every round is a deduction puzzle. You reason from clues such as nationality, position, clubs, leagues, era and honours until only one footballer fits. Each guess teaches you something, even when it's wrong.",
          },
        ],
      },
      {
        id: "data",
        heading: "Where the football data comes from",
        blocks: [
          {
            type: "p",
            text: "Footballer facts are imported from [Wikidata](https://www.wikidata.org), whose structured data is available under CC0, and short descriptions come from [Wikipedia](https://www.wikipedia.org) under CC BY-SA 4.0. Data is collected through their public APIs with rate-limited, identified requests.",
          },
          {
            type: "p",
            text: "The data is used only to run the game. There is no public footballer directory: you only see a footballer's details when they are part of your own game.",
          },
        ],
      },
      {
        id: "gaps",
        heading: "How we handle gaps in the data",
        blocks: [
          {
            type: "list",
            items: [
              "Facts missing from the sources stay missing. We never fill them with guesses.",
              "A missing fact is answered **Unknown**, never **No**. For example, “played for club X” is only answered No when the recorded club history is complete enough.",
              "Nationality, meaning who a player represents, is kept separate from country of birth.",
              "Footballers with too little reliable data are kept out of the daily puzzles.",
            ],
          },
          {
            type: "p",
            text: "Spotted a mistake? Corrections made on Wikidata reach the game the next time the data is refreshed, or you can [tell us about it](/contact).",
          },
        ],
      },
      {
        id: "independent",
        heading: "Independent and unofficial",
        blocks: [
          {
            type: "p",
            text: "Guess the Footballer is not affiliated with, endorsed by or sponsored by any club, league, federation or player. Names are used only to identify the footballers in the game.",
          },
        ],
      },
    ],
    related: ["guessingGame", "contact", "privacy"],
  },

  contact: {
    path: "/contact",
    label: "Contact",
    meta: {
      title: "Contact Guess the Footballer – Feedback, Bugs & Data Fixes",
      description:
        "Get in touch about Guess the Footballer: report a bug, suggest a feature, flag a data mistake, or ask about your account and privacy.",
    },
    eyebrow: "Contact",
    h1: "Contact us",
    intro:
      "Found a bug, spotted a wrong fact or have an idea for the game? Send us a message. Please don't include passwords or other sensitive details.",
    sections: [
      {
        id: "topics",
        heading: "Before you write",
        blocks: [
          {
            type: "list",
            items: [
              "**Data mistakes**: name the footballer and the fact that looks wrong. If you can, include a link to a reliable source.",
              "**Bugs**: tell us what you were doing, what you expected and what happened, plus your browser and device.",
              "**Account and privacy**: write from the e-mail address on your account so we can verify it's you.",
            ],
          },
        ],
      },
    ],
    related: ["about", "privacy", "howToPlay"],
  },

  privacy: {
    path: "/privacy",
    label: "Privacy policy",
    meta: {
      title: "Privacy Policy – Guess the Footballer",
      description:
        "How Guess the Footballer collects, uses and protects your data: account details, cookies, gameplay statistics, contact messages and optional analytics.",
    },
    eyebrow: "Legal",
    h1: "Privacy policy",
    intro:
      "This policy explains what personal data Guess the Footballer collects, why, and what choices you have. Guess the Footballer is operated by {operator} (“we”, “us”).",
    updated: "2026-12-08",
    sections: [
      {
        id: "collect",
        heading: "What we collect",
        blocks: [
          {
            type: "list",
            items: [
              "**Guest play**: if you play without signing up, we create a guest account with a generated name (a footballer's name and a number, such as “Zidane #48213”) and no e-mail address or password. It is linked to your browser by the session cookie.",
              "**Account details**: your e-mail address, username and password. Passwords are stored only as a one-way Argon2id hash.",
              "**Sign in with Google**: if you choose it, Google tells us your e-mail address (and that Google has verified it) and a unique account number for your Google account. We do not receive your Google password, and we do not ask for your name, photo or contacts.",
              "**Profile details you choose to add**: display name, bio, country, favourite club and avatar.",
              "**Gameplay data**: daily guesses, multiplayer questions, answers and guesses, scores, statistics and achievements.",
              "**Sign-in sessions**: a hashed session token, when it was created and last used, and your browser's user-agent string.",
              "**Contact messages**: the name, e-mail address and message you send through the contact form.",
              "**Technical data**: your IP address is used briefly to limit abusive traffic and is not stored in our database or written to our application logs.",
            ],
          },
        ],
      },
      {
        id: "use",
        heading: "How we use it",
        blocks: [
          {
            type: "list",
            items: [
              "To run your account and the game, including leaderboards and multiplayer.",
              "To send e-mails you need, such as address verification and password resets. We do not send marketing e-mails.",
              "To keep the service secure, for example by rate-limiting sign-in attempts.",
              "To answer your messages.",
              "If you accept analytics cookies, to understand in aggregate how the site is used.",
            ],
          },
          {
            type: "p",
            text: "Where data-protection law requires a legal basis, we rely on performing our agreement with you (running your account and games), our legitimate interests (security and improving the game) and your consent (analytics cookies).",
          },
        ],
      },
      {
        id: "public",
        heading: "What other players can see",
        blocks: [
          {
            type: "p",
            text: "Your username, display name, avatar, the profile details you add, your statistics and achievements are visible to other players. Registered accounts appear on leaderboards; guests do not. Your e-mail address is never shown to other players.",
          },
        ],
      },
      {
        id: "cookies",
        heading: "Cookies and local storage",
        blocks: [
          {
            type: "table",
            caption: "Cookies and storage used by Guess the Footballer",
            head: ["Name", "Purpose", "Duration"],
            rows: [
              ["gtf_session", "Keeps you signed in, as a guest or with an account (HttpOnly, not readable by scripts)", "Up to 30 days"],
              ["gtf_oauth_state", "Only while you sign in with Google: protects that sign-in against forgery", "10 minutes"],
              ["gtf_csrf", "Protects forms and actions against cross-site request forgery", "Up to 30 days"],
              ["gtf_consent (local storage)", "Remembers your analytics choice", "Until you clear it"],
              ["Analytics cookies", "Only if analytics is enabled and you accept: aggregate usage statistics", "Set by the analytics provider"],
            ],
          },
          {
            type: "p",
            text: "The session and security cookies are strictly necessary and do not track you across other websites.",
          },
        ],
      },
      {
        id: "sharing",
        heading: "Who we share data with",
        blocks: [
          {
            type: "p",
            text: "We do not sell your personal data. We use service providers to host the site and the database and to deliver e-mail, Google if you choose to sign in with Google, and, only if you accept analytics, an analytics provider. They process data on our behalf or, for Google sign-in, under their own privacy policy. We may disclose data where the law requires it.",
          },
        ],
      },
      {
        id: "retention",
        heading: "How long we keep data",
        blocks: [
          {
            type: "list",
            items: [
              "Account, profile and gameplay data: while your account exists.",
              "Guest accounts: while the guest session lasts (up to 30 days), then they are deleted automatically. A guest that never played is deleted after one day. Guests that took part in a multiplayer game are kept, because that game stays in the other players' history.",
              "Sign-in sessions: until they expire or you sign out; expired sessions are deleted automatically.",
              "Contact messages: as long as needed to handle your request.",
              "Rate-limiting data: minutes to an hour.",
            ],
          },
        ],
      },
      {
        id: "security",
        heading: "Security",
        blocks: [
          {
            type: "p",
            text: "Connections are encrypted with HTTPS, passwords are hashed, session cookies cannot be read by scripts, and changing your password signs out your other sessions. No system is perfectly secure, so please use a password you don't use elsewhere.",
          },
        ],
      },
      {
        id: "rights",
        heading: "Your choices and rights",
        blocks: [
          {
            type: "p",
            text: "You can view and correct your profile in Settings at any time. You can ask us for a copy of your data, or for your account and data to be deleted, through the [contact page](/contact). Depending on where you live you may also have rights to restrict or object to processing and to complain to a data-protection authority.",
          },
        ],
      },
      {
        id: "children",
        heading: "Children",
        blocks: [
          {
            type: "p",
            text: "Guess the Footballer is not directed at children under 13, and we do not knowingly collect their personal data.",
          },
        ],
      },
      {
        id: "changes",
        heading: "Changes to this policy",
        blocks: [
          {
            type: "p",
            text: "If we change this policy we will update the date at the top of this page, and give notice on the site before significant changes take effect.",
          },
        ],
      },
    ],
    related: ["terms", "contact", "about"],
  },

  terms: {
    path: "/terms",
    label: "Terms and conditions",
    meta: {
      title: "Terms and Conditions – Guess the Footballer",
      description:
        "The terms for using Guess the Footballer: accounts, fair play, behaviour in multiplayer games, the football data, availability and liability.",
    },
    eyebrow: "Legal",
    h1: "Terms and conditions",
    intro:
      "These terms apply when you use Guess the Footballer, which is operated by {operator} (“we”, “us”). By creating an account or playing, you agree to them.",
    updated: "2026-12-08",
    sections: [
      {
        id: "service",
        heading: "The service",
        blocks: [
          {
            type: "p",
            text: "Guess the Footballer is a free, fan-made football guessing game. It is not affiliated with, endorsed by or sponsored by any club, league, federation or player.",
          },
        ],
      },
      {
        id: "accounts",
        heading: "Your account",
        blocks: [
          {
            type: "list",
            items: [
              "Give accurate details and keep your password to yourself. You're responsible for activity on your account.",
              "One account per person. Accounts are personal and may not be sold or transferred.",
              "Usernames and profile text must not be offensive, misleading, or impersonate another person.",
              "Guest names pair a famous footballer's name with a number. They are playful labels and do not suggest any connection with that player.",
              "You can play as a guest. Guest progress lives in your browser's session: if you sign out or clear your cookies, it cannot be recovered. Create an account to keep it.",
            ],
          },
        ],
      },
      {
        id: "fair-play",
        heading: "Fair play and behaviour",
        blocks: [
          {
            type: "list",
            items: [
              "Don't cheat: no bots, scripts, automated play or attempts to discover hidden answers.",
              "Don't scrape the site or the game's football data, and don't overload the service.",
              "Don't exploit bugs. Please report them through the contact page instead.",
              "Be respectful in questions and profile text. Harassment, hate speech and spam are not allowed.",
              "Answer other players' questions honestly.",
            ],
          },
          {
            type: "p",
            text: "We may remove content, reset results, or suspend or close accounts that break these rules.",
          },
        ],
      },
      {
        id: "content",
        heading: "Content you provide",
        blocks: [
          {
            type: "p",
            text: "You keep ownership of the questions, answers and profile text you write. You allow us to store and display them within the game for as long as needed to run it.",
          },
        ],
      },
      {
        id: "data",
        heading: "Football data",
        blocks: [
          {
            type: "p",
            text: "Footballer facts come from Wikidata and Wikipedia and are used under their licences. We work to keep them accurate, but they may be incomplete or out of date, and game results are based on the data as it stands.",
          },
        ],
      },
      {
        id: "availability",
        heading: "Availability and changes",
        blocks: [
          {
            type: "p",
            text: "We aim to keep the game available but don't guarantee it will always be online or free of errors. We may change, pause or retire features, and update these terms. When we do, we'll update the date at the top of this page.",
          },
        ],
      },
      {
        id: "liability",
        heading: "Liability",
        blocks: [
          {
            type: "p",
            text: "The game is provided “as is”. To the extent permitted by law, we are not liable for indirect or consequential losses, or for losses caused by events outside our reasonable control. Nothing in these terms limits liability that cannot be limited by law.",
          },
        ],
      },
      {
        id: "contact",
        heading: "Contact",
        blocks: [{ type: "p", text: "Questions about these terms? Use the [contact page](/contact)." }],
      },
    ],
    related: ["privacy", "contact", "about"],
  },
};

export const PUBLIC_PAGE_KEYS = Object.keys(pages) as PageKey[];

/** Date the public copy last changed (used as the sitemap's lastModified). Update with content edits. */
export const CONTENT_UPDATED = "2026-12-08";
