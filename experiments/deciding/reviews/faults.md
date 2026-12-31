# What the reviews found, in one line each

In our words, from the reports and the commits that followed. The reports themselves are not here: they quote the whole program, line by line, as it was that day.

**1. GPT-6.3 Astra, the version before it was written anew.** 23 problems. "Tried" = shown by running it (9), "read" = seen in the code, sure (12), "if" = only under certain conditions (2).

1. Switching control off did not reach the connection that was already open. read
2. "Don't send", "has it been sent?" and other answers could count as leave to send. tried
3. One yes for a dangerous step, and the control in that place may be another by then. tried
4. "Say yes" and "click yes" were kept in two places that could disagree. read
5. A few more steps after the user had taken the mouse, and the pointer pulled back. read
6. The app's own click could be taken for the user's hand. tried
7. A lost connection during dictation: what is dictated could become a request. read
8. Dictation called off, and the words were written all the same. tried
9. Speaking interrupts a job; if the words then prove to be nothing, the old job goes on. if
10. After the first step a noise could hand in the whole sentence a second time. tried
11. The second recogniser missing and the second recogniser broken were treated in opposite ways. read
12. Echo cancelling was reported before it was on. read
13. A change of model in between: the thinking ahead of one, the question to the other. tried
14. The menu could name another model than the one in use. read
15. A picture was used before its data had arrived; after a change of display an old picture for a new screen. read
16. Waiting that ended without the thing waited for, and the next step was done anyway. read
17. No first picture, or a tool call with bad arguments: "working" for ever. tried in part
18. The plus key got lost in shortcuts. read
19. The check whether the text is complete let a sentence of the opposite meaning pass. tried
20. The install script stopped on a new Mac. read
21. Settings changed in the window came back as they were after a restart. read
22. After a new connection the receipt of an old step could be taken for a new one. if
23. A word list with a mistake in it: "the old one is kept", but only half of it was. tried

**2. Seven rounds by Claude, each time one that had not seen the program before, on the version written anew.** The number of faults was not noted; the commits name 27 kinds.

- first: a stop did not always end properly; a yes counted for something else than what was asked; orders to send with a "not" in them; coughs while words were being replaced
- second: a recogniser that hangs; words called off right after the key; a key sent to the wrong service; thinking ahead for nobody
- third: the app and the brain disagreed whether a question was open; a dictation nobody ended; the microphone open after being muted; trust in another small app on the desktop that was not running
- fourth: a dictation that never began was shown as on; two brains at once; scrolling with the user's own keys held
- fifth: what an order to send is; a yes begun before the question; a noise after the yes; words that were stopped; Esc in the middle of a sentence
- sixth: rules for "send" given up, the model asked instead; a yes in the terminal, in the last moment, after unmuting
- seventh: the rest of a sentence taken for a request; waiting where nothing goes out; the model not started up when it was chosen

**3. GPT-6.3 Astra again, after these seven.** 8 findings, all shown with small test programs, except the parts that are in Swift: one yes could buy the wrong item or buy twice; it could send after "don't send" when the sound broke off; the wrong window was asked whether sending is allowed; a yes could send another draft; the end of a dictation could turn muted speech into a request; corrections could hit another field; a change to a model elsewhere took private talk along; saving during a download made it deaf.

**4. Claude once more, on the repairs.** 5 kinds: Esc from two sides, forms that may be sent in, counters and clocks, line breaks in dictation, "send it" for the other small app.

**5. Random sessions** ([rewrite/random-sessions.py](../rewrite/random-sessions.py)). 1: a yes begun up to 0.1 s before the question counted, and it paid.

**6. The new waiting, looked at by three Claudes, then by Gemini.** Gemini reported 5 that the three had not: the thing waited for is there on the very first picture and is never seen; a small button that lights up is too small a change; a blinking caret keeps the model busy; an old picture compared with itself; the wrong window of the same app watched.

**7. The user's own commands, by a new Claude, then by Gemini.** Claude: 10 (number from our notes). Gemini: 7, of which we took 5 for real: run twice when the user speaks on just as it ends; run twice when the user goes on a second time; a yes to a question nobody had heard yet; the window says "changed elsewhere" at the second saving; news of a command while a draft waits for a yes.
