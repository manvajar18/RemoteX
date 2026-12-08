import time

import assistant_actions as aa
import llm

PHRASES = [
    "open notepad",
    "please launch the chrome browser for me",
    "open file manager",
    "can you open my resume",
    "show me the downloads folder",
    "what is the weather today",
    "delete all my files",
]

print("Model:", llm.AI_MODEL, llm.status())
for text in PHRASES:
    start = time.time()
    try:
        d = llm.ask(text, aa.build_prompt(), list(aa.ACTIONS) + ["unknown"])
    except llm.AIError as e:
        print("AI error:", e)
        break
    print(f"{time.time() - start:4.1f}s  {text!r} -> {d}")