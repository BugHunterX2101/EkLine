"""Authored bilingual tutor message templates and Mistake Card builder."""

from __future__ import annotations

from typing import Any

from app.models import CardOut, Language

# ---------------------------------------------------------------------------
# General phase & flow templates (all <= 2 short sentences, ending in action)
# ---------------------------------------------------------------------------

TEMPLATES: dict[str, dict[Language, str]] = {
    "confirm": {
        "en": "Is this what you wrote? Fix any line I read wrongly.",
        "hinglish": "Kya tumne yahi likha hai? Agar kuch galat padha ho toh theek karo.",
    },
    "suspect": {
        "en": "One step breaks. Which line do you trust least?",
        "hinglish": "Ek step toot raha hai. Kis line par sabse kam bharosa hai?",
    },
    "suspect_rounded": {
        "en": "One line looks rounded too early. Which line do you trust least?",
        "hinglish": "Ek line mein rounding jaldi ho gayi lagti hai. Kis line par sabse kam bharosa hai?",
    },
    "suspect_after_unchecked": {
        "en": "A step breaks at or just before one of these lines. Which line do you trust least?",
        "hinglish": "Inmein se ek line par ya uske just pehle step toota hai. Kis line par sabse kam bharosa hai?",
    },
    "unfinished": {
        "en": "Every line so far holds. Write your next step.",
        "hinglish": "Ab tak ki saari lines sahi hain. Agla step likho.",
    },
    "unfinished_unchecked": {
        "en": "I could not read some of your working as maths, so I have not checked it. Nothing I could read breaks. Rewrite that part or write your next step.",
        "hinglish": "Tumhare kaam ka kuch hissa main maths ki tarah padh nahi paaya, isliye use check nahi kiya. Jo padh paaya usmein koi galti nahi hai. Woh hissa dobara likho ya agla step likho.",
    },
    "substitute": {
        "en": "Your line says {var} = {value} works. Put {value} into the left side of {prev_line} — what do you get?",
        "hinglish": "Tumhari line kehti hai {var} = {value} sahi hai. {prev_line} ke left side mein {value} rakho — kya aaya?",
    },
    "find_another": {
        "en": "One solution disappeared here. Can you find another number that makes {prev_line} true?",
        "hinglish": "Yahan ek solution gayab ho gaya. Kya koi aur number {prev_line} ko sahi banata hai?",
    },
    "compare": {
        "en": "Put {value} into the left side of {prev_line}. What number do you get?",
        "hinglish": "{prev_line} ke left side mein {value} rakho. Kya number aaya?",
    },
    "probe_fallback": {
        "en": "Test a number in the line above. What number do you get?",
        "hinglish": "Upar wali line mein ek number rakh kar dekho. Kya number aaya?",
    },
    "probe_ok_substitute": {
        "en": "Yes, that gives {expected}, not {rhs}. Rewrite the broken line so both sides agree.",
        "hinglish": "Haan, isse {expected} aaya, {rhs} nahi. Ab tooti hui line dobara likho.",
    },
    "probe_ok_find_another": {
        "en": "Yes, that number works in the line above. Rewrite the broken line so it keeps that solution.",
        "hinglish": "Haan, woh number upar wali line mein sahi hai. Ab tooti hui line dobara likho.",
    },
    "probe_ok_compare": {
        "en": "Right, the left side gives {expected}. Now rewrite the broken line carefully.",
        "hinglish": "Sahi, left side se {expected} aaya. Ab tooti hui line dhyan se dobara likho.",
    },
    "pick_wrong_holds": {
        "en": "That step holds. Look at {line} — what did you do from the line above?",
        "hinglish": "Yeh step sahi hai. {line} dekho — upar wali line se yeh kaise aayi?",
    },
    "pick_wrong_carried": {
        "en": "That line follows from the one above, so the break is earlier. Look at {line} — what did you do to get it?",
        "hinglish": "Yeh line upar wali se sahi aayi hai, galti pehle hai. {line} dekho — yeh kaise aayi?",
    },
    "pick_wrong_unchecked": {
        "en": "I could not check that line, and an earlier step broke. Look at {line} — what did you do to get it?",
        "hinglish": "Main woh line check nahi kar paaya, par pehle ek step toota hai. {line} dekho — yeh kaise aayi?",
    },
    "pick_wrong_other_broke": {
        "en": "An earlier step broke first. Look at {line} — what did you do to get it?",
        "hinglish": "Pehle ek aur step toota tha. {line} dekho — yeh kaise aayi?",
    },
    "locate": {
        "en": "Look at {line} — what did you do from the line above?",
        "hinglish": "{line} dekho — upar wali line se yeh kaise aayi?",
    },
    "ok_line": {
        "en": "That step holds. Write your next line.",
        "hinglish": "Yeh step sahi hai. Apni agli line likho.",
    },
    "same_line": {
        "en": "That is the same as the line before. Take one new step forward.",
        "hinglish": "Yeh toh pehle wali line hi hai. Ek naya step aage likho.",
    },
    "rounded": {
        "en": "Check your rounding and keep exact fractions or surds. Rewrite that line.",
        "hinglish": "Apni rounding check karo aur exact fraction ya surd likho. Yeh line dobara likho.",
    },
    "guess_barrier": {
        "en": "Show me the step in between before writing {var} alone. Write that middle step.",
        "hinglish": "Seedha {var} likhne se pehle beech ka step dikhao. Beech wala step likho.",
    },
    "idk_prefix": {
        "en": "No worries, let us try a smaller hint.",
        "hinglish": "Koi baat nahi, ek chhota hint lete hain.",
    },
    "refuse": {
        "en": "I won't solve it, but I can make the step smaller.",
        "hinglish": "Answer nahi bataunga, par step chhota kar sakta hoon.",
    },
    "prove_enter_from_fix": {
        "en": "Nice fix! Now solve a fresh one on your own: {twin} — write your first step.",
        "hinglish": "Badhiya sudhaar! Ab apne aap ek naya sawaal hal karo: {twin} — pehla step likho.",
    },
    "prove_enter_from_correct": {
        "en": "Every step in your work holds! Now try a fresh question: {twin} — write your first step.",
        "hinglish": "Tumhara poora kaam sahi hai! Ab ek naya sawaal try karo: {twin} — pehla step likho.",
    },
    "prove_enter_from_correct_unchecked": {
        "en": "Your answer is right. I skipped the part I could not read as maths. Now try a fresh question: {twin} — write your first step.",
        "hinglish": "Tumhara answer sahi hai. Jo hissa maths ki tarah padh nahi paaya, use chhod diya. Ab ek naya sawaal try karo: {twin} — pehla step likho.",
    },
    "prove_ok_line": {
        "en": "That step holds. Write your next line.",
        "hinglish": "Yeh step sahi hai. Apni agli line likho.",
    },
    "prove_retry": {
        "en": "That step broke on the practice question. Try this fresh one: {twin}.",
        "hinglish": "Practice sawaal mein ek step toot gaya. Yeh naya sawaal try karo: {twin}.",
    },
    "prove_retry_idk": {
        "en": "No problem, let us try a fresh practice question. Write the first step for {twin}.",
        "hinglish": "Koi baat nahi, ek naya practice sawaal try karte hain. {twin} ka pehla step likho.",
    },
    "understood": {
        "en": "You proved it on a fresh question! Check your Mistake Card below.",
        "hinglish": "Tumne naye sawaal par saabit kar diya! Neeche apna Mistake Card dekho.",
    },
    "not_yet": {
        "en": "Not yet, and that is fine. Read what to ask your teacher below.",
        "hinglish": "Abhi nahi hua, koi baat nahi. Neeche dekho teacher se kya poochhna hai.",
    },
    "distress": {
        "en": "It sounds like you are going through a tough time, so we are pausing maths here. Please talk to a trusted adult or call Tele-MANAS free 24x7 at 14416.",
        "hinglish": "Lagta hai tum mushkil waqt se guzar rahe ho, isliye maths yahin rok rahe hain. Kisi bharosemand bade se baat karo ya Tele-MANAS par 14416 (free, 24x7) par call karo.",
    },
}

# ---------------------------------------------------------------------------
# Level 3: Smaller example with other numbers (checked against forbidden roots)
# ---------------------------------------------------------------------------

SMALL_CANDIDATES: dict[str, list[dict[str, Any]]] = {
    "square_over_sum": [
        {
            "roots": (),
            "en": "Notice (2+3)^2 is 25 rather than 2^2+3^2, so include the middle terms and rewrite your line.",
            "hinglish": "Dekho (2+3)^2 = 25 hota hai na ki 2^2+3^2, isliye middle terms ke saath line dobara likho.",
        },
        {
            "roots": (),
            "en": "Notice (1+4)^2 is 25 rather than 1^2+4^2, so include the middle terms and rewrite your line.",
            "hinglish": "Dekho (1+4)^2 = 25 hota hai na ki 1^2+4^2, isliye middle terms ke saath line dobara likho.",
        },
    ],
    "divided_by_variable": [
        {
            "roots": (0, 3),
            "en": "In {var}^2=3{var}, moving 3{var} left keeps all solutions instead of dropping one, so rewrite your line.",
            "hinglish": "{var}^2=3{var} mein 3{var} ko left laane se saare solutions bachte hain, toh apni line dobara likho.",
        },
        {
            "roots": (0, 4),
            "en": "In {var}^2=4{var}, moving 4{var} left keeps all solutions instead of dropping one, so rewrite your line.",
            "hinglish": "{var}^2=4{var} mein 4{var} ko left laane se saare solutions bachte hain, toh apni line dobara likho.",
        },
        {
            "roots": (0, 7),
            "en": "In {var}^2=7{var}, moving 7{var} left keeps all solutions instead of dropping one, so rewrite your line.",
            "hinglish": "{var}^2=7{var} mein 7{var} ko left laane se saare solutions bachte hain, toh apni line dobara likho.",
        },
    ],
    "factor_sign": [
        {
            "roots": (3, -1),
            "en": "In {var}({var}-3)+1({var}-3)=0, the leftover bracket keeps +1 as ({var}-3)({var}+1)=0, so factor yours the same way.",
            "hinglish": "{var}({var}-3)+1({var}-3)=0 mein bacha bracket +1 ke saath ({var}-3)({var}+1)=0 banta hai, apna factor likho.",
        },
        {
            "roots": (4, -3),
            "en": "In {var}({var}-4)+3({var}-4)=0, the factors are ({var}-4)({var}+3)=0, so factor yours the same way.",
            "hinglish": "{var}({var}-4)+3({var}-4)=0 mein factors ({var}-4)({var}+3)=0 bante hain, ab apna factor likho.",
        },
        {
            "roots": (6, -1),
            "en": "In {var}({var}-6)+1({var}-6)=0, the factors are ({var}-6)({var}+1)=0, so factor yours the same way.",
            "hinglish": "{var}({var}-6)+1({var}-6)=0 mein factors ({var}-6)({var}+1)=0 bante hain, ab apna factor likho.",
        },
    ],
    "lost_plus_minus": [
        {
            "roots": (3, -3),
            "en": "For {var}^2=9, both 3 and -3 square to 9, so include both signs and rewrite your line.",
            "hinglish": "{var}^2=9 ke liye 3 aur -3 dono ka square 9 hai, isliye dono signs ke saath line likho.",
        },
        {
            "roots": (5, -5),
            "en": "For {var}^2=25, both 5 and -5 square to 25, so include both signs and rewrite your line.",
            "hinglish": "{var}^2=25 ke liye 5 aur -5 dono ka square 25 hai, isliye dono signs ke saath line likho.",
        },
        {
            "roots": (6, -6),
            "en": "For {var}^2=36, both 6 and -6 square to 36, so include both signs and rewrite your line.",
            "hinglish": "{var}^2=36 ke liye 6 aur -6 dono ka square 36 hai, isliye dono signs ke saath line likho.",
        },
    ],
}

SMALL: dict[str, dict[Language, str]] = {
    tag: {
        "en": cands[0]["en"],
        "hinglish": cands[0]["hinglish"],
    }
    for tag, cands in SMALL_CANDIDATES.items()
}

# ---------------------------------------------------------------------------
# Level 4: Picture described in words (2 tries per tag)
# ---------------------------------------------------------------------------

PICTURE: dict[str, dict[Language, tuple[str, str]]] = {
    "square_over_sum": {
        "en": (
            "Picture a square of side {var}+{a} with {var}^2, {c}, and two {a}{var} side strips, then rewrite your line with all four pieces.",
            "The two {a}{var} rectangles in the picture add up to {two_a}{var}, so include that middle piece and rewrite your line.",
        ),
        "hinglish": (
            "Side {var}+{a} wale square mein {var}^2, {c}, aur do {a}{var} pattiyan hain — chaaron hisse jodkar line likho.",
            "Picture ki dono {a}{var} pattiyan milkar {two_a}{var} banati hain — ab line dobara likho.",
        ),
    },
    "divided_by_variable": {
        "en": (
            "Dividing by {var} erases a valid branch, so move all terms to one side and rewrite your line.",
            "Picture pulling {var} outside a bracket so a product equals zero, and rewrite your line.",
        ),
        "hinglish": (
            "{var} se divide karne par ek rasta gayab hota hai, isliye sab ek taraf laakar line likho.",
            "{var} ko bracket ke baahar common nikaal kar product = 0 likho.",
        ),
    },
    "factor_sign": {
        "en": (
            "Treat the shared bracket as one box and keep the sign before the second term when writing your two factors.",
            "Picture the sign in front of the second group staying inside the second bracket, then rewrite your line.",
        ),
        "hinglish": (
            "Common bracket ko ek box maano aur doosre group ke aage ka sign doosre bracket mein rakho.",
            "Doosre group ke aage wala sign doosre bracket ke andar hi rehta hai, ab line dobara likho.",
        ),
    },
    "lost_plus_minus": {
        "en": (
            "On a number line, two opposite numbers sit the same distance from zero, so they have the same square; write both in your line.",
            "Both a positive number and its negative opposite give the same square, so write both with ± or 'or'.",
        ),
        "hinglish": (
            "Number line par do opposite numbers ka square barabar hota hai, toh dono values likho.",
            "Positive aur negative dono ka square same aata hai, isliye ± ya 'or' se dono likho.",
        ),
    },
    "none": {
        "en": (
            "Compare {prev_line} with {line} term by term and rewrite your step.",
            "Check every sign and number as you step from {prev_line}, then write your line again.",
        ),
        "hinglish": (
            "{prev_line} aur {line} ke har term ko milaao aur step dobara likho.",
            "{prev_line} se aage badhte waqt har sign check karo aur line dobara likho.",
        ),
    },
}

# ---------------------------------------------------------------------------
# Level 5: One-sentence rule (2 tries per tag)
# ---------------------------------------------------------------------------

RULE: dict[str, dict[Language, tuple[str, str]]] = {
    "square_over_sum": {
        "en": (
            "Rule: ({var}+a)^2 expands to {var}^2+2a{var}+a^2, so include the middle term and rewrite your line.",
            "Remember the middle 2a{var} term when squaring a sum, and write all three terms.",
        ),
        "hinglish": (
            "Rule: ({var}+a)^2 = {var}^2+2a{var}+a^2 hota hai, isliye middle term ke saath line likho.",
            "Sum ka square karte waqt 2a{var} term zaroor likho — apni line dobara likho.",
        ),
    },
    "divided_by_variable": {
        "en": (
            "Rule: never divide both sides by {var}, instead subtract to one side and factor out {var}.",
            "Move every term to one side and pull {var} out as a common factor.",
        ),
        "hinglish": (
            "Rule: dono taraf {var} se divide mat karo, balki ek taraf laakar {var} common lo.",
            "Saare terms ek taraf laao aur {var} ko common factor bana kar likho.",
        ),
    },
    "factor_sign": {
        "en": (
            "Rule: keep the sign in front of the second term inside the second bracket when you factor.",
            "Pull out the common bracket and place the remaining terms with their original signs in the other bracket.",
        ),
        "hinglish": (
            "Rule: factor karte waqt doosre term ke aage ka sign doosre bracket mein hi rakho.",
            "Common bracket alag karo aur bache hue terms ko unke asli sign ke saath doosre bracket mein likho.",
        ),
    },
    "lost_plus_minus": {
        "en": (
            "Rule: taking a square root gives both + and − values, so write both with ± or 'or'.",
            "Every positive square has two opposite square roots, so show both in your line.",
        ),
        "hinglish": (
            "Rule: square root lene par + aur − dono values aati hain, toh dono likho.",
            "Har positive square ke do opposite roots hote hain, dono likhkar line dobara bhejo.",
        ),
    },
    "none": {
        "en": (
            "Rule: every step must keep the exact same solutions as {prev_line}, so check signs and rewrite it.",
            "Undo one operation at a time on both sides of {prev_line} and write your step.",
        ),
        "hinglish": (
            "Rule: har step mein {prev_line} ke wahi solutions rehne chahiye, toh sign check karke likho.",
            "{prev_line} par ek-ek operation dhyan se karo aur naya step likho.",
        ),
    },
}

# Exported catalogue alias matching Technical Document naming
REVEALS: dict[str, dict[str, Any]] = {
    "small": SMALL,
    "picture": PICTURE,
    "rule": RULE,
}

# ---------------------------------------------------------------------------
# Mistake Card copy
# ---------------------------------------------------------------------------

CARD: dict[str, dict[str, dict[Language, str]]] = {
    "not_yet_by_tag": {
        "square_over_sum": {
            "en": "Still shaky: expanding a squared bracket.",
            "hinglish": "Abhi pakka nahi: squared bracket ko expand karna.",
        },
        "divided_by_variable": {
            "en": "Still shaky: keeping all solutions instead of dividing by the variable.",
            "hinglish": "Abhi pakka nahi: variable se divide kiye bina saare solutions bachana.",
        },
        "factor_sign": {
            "en": "Still shaky: keeping signs accurate when factorising.",
            "hinglish": "Abhi pakka nahi: factor karte waqt signs sahi rakhna.",
        },
        "lost_plus_minus": {
            "en": "Still shaky: keeping both + and − roots when taking a square root.",
            "hinglish": "Abhi pakka nahi: square root lene par + aur − dono roots likhna.",
        },
        "none": {
            "en": "Still shaky: keeping each step equivalent to the line above.",
            "hinglish": "Abhi pakka nahi: har step ko upar wali line ke barabar rakhna.",
        },
    },
    "ask_teacher_by_tag": {
        "square_over_sum": {
            "en": "Why are there two middle rectangles when expanding ({var} + a)^2?",
            "hinglish": "({var} + a)^2 expand karte waqt beech mein do rectangles kyun aate hain?",
        },
        "divided_by_variable": {
            "en": "Why do we lose a solution when we divide both sides by {var}?",
            "hinglish": "Dono taraf {var} se divide karne par ek solution kyun chhoot jaata hai?",
        },
        "factor_sign": {
            "en": "How do I keep track of the sign inside the second bracket when factoring by grouping?",
            "hinglish": "Grouping se factor karte waqt doosre bracket ka sign kaise dhyan rakhun?",
        },
        "lost_plus_minus": {
            "en": "Why does taking the square root of an equation give both + and − answers?",
            "hinglish": "Equation ka square root lene par + aur − dono answers kyun aate hain?",
        },
        "none": {
            "en": "How can I check with a quick number whether my step kept the same solutions?",
            "hinglish": "Chhote number se kaise check karun ki mera step upar wali line ke barabar hai?",
        },
    },
}


def say(key: str, language: Language = "en", **slots: Any) -> str:
    """Format an authored template by key and language."""
    lang: Language = "hinglish" if language == "hinglish" else "en"
    entry = TEMPLATES.get(key)
    if entry is None:
        raise KeyError(f"Unknown message key: {key!r}")
    tpl = entry.get(lang) or entry["en"]
    return tpl.format(**slots) if slots else tpl


def say_scaffold(
    group: str,
    tag: str,
    language: Language = "en",
    try_idx: int = 0,
    **slots: Any,
) -> str:
    """Format a level 3/4/5 scaffold template for a tag and try index."""
    lang: Language = "hinglish" if language == "hinglish" else "en"
    resolved_tag = tag if tag in PICTURE else "none"

    if group == "small":
        tag_map = SMALL.get(resolved_tag)
        if tag_map is None:
            return say("locate", lang, **slots)
        tpl = tag_map[lang]
        return tpl.format(**slots) if slots else tpl

    table = PICTURE if group == "picture" else RULE
    variants = table[resolved_tag][lang]
    idx = min(max(0, try_idx), len(variants) - 1)
    tpl = variants[idx]
    return tpl.format(**slots) if slots else tpl


def build_card(
    *,
    status: str,
    root_tag: str,
    language: Language,
    try_next: str,
    all_correct: bool,
    picked_right: bool,
    probed: bool,
    fixed: bool,
    solved_twin: bool,
    looked_back: bool,
    var: str = "x",
) -> CardOut:
    """Build a Mistake Card whose can_do claims ONLY observed student actions."""
    lang: Language = "hinglish" if language == "hinglish" else "en"
    tag_key = root_tag if root_tag in CARD["not_yet_by_tag"] else "none"

    if lang == "hinglish":
        actions: list[str] = []
        if all_correct:
            actions.append("apna sawaal sahi tareeke se hal karna")
        if picked_right:
            actions.append("toota hua step dhoondhna")
        if probed:
            actions.append("number daalkar step test karna")
        if fixed:
            actions.append("madad ke saath step sudhaarna")
        if solved_twin:
            actions.append("naya sawaal apne aap hal karna")
        if not actions:
            if looked_back:
                actions.append("apne steps ko line by line dekhna")
            else:
                actions.append("apna likha hua kaam check karna")
        can_do = ", ".join(actions).capitalize() + "."
        if status == "understood":
            not_yet = (
                "Kuch nahi — tumne dono sawaal sahi hal kiye."
                if all_correct
                else "Abhi kuch nahi — tumne apna step sudhaara aur naya sawaal khud hal kiya."
            )
            ask_teacher = (
                "Kya main aise hi alag-alag coefficients wale sawal aur practice kar sakta hoon?"
                if all_correct
                else CARD["ask_teacher_by_tag"][tag_key]["hinglish"]
            )
        else:
            not_yet = CARD["not_yet_by_tag"][tag_key]["hinglish"]
            ask_teacher = CARD["ask_teacher_by_tag"][tag_key]["hinglish"]
    else:
        actions = []
        if all_correct:
            actions.append("solve the equation cleanly")
        if picked_right:
            actions.append("spot the broken line")
        if probed:
            actions.append("test a step with a number")
        if fixed:
            actions.append("fix a step with guidance")
        if solved_twin:
            actions.append("solve a fresh question on your own")
        if not actions:
            if looked_back:
                actions.append("review your working line by line")
            else:
                actions.append("check your written working")
        can_do = ", ".join(actions).capitalize() + "."
        if status == "understood":
            not_yet = (
                "None — you solved both cleanly."
                if all_correct
                else "Nothing for now — you fixed your step and solved a fresh one on your own."
            )
            ask_teacher = (
                "Can I try mixed practice with harder coefficients next?"
                if all_correct
                else CARD["ask_teacher_by_tag"][tag_key]["en"]
            )
        else:
            not_yet = CARD["not_yet_by_tag"][tag_key]["en"]
            ask_teacher = CARD["ask_teacher_by_tag"][tag_key]["en"]

    return CardOut(
        status=status,
        can_do=can_do,
        not_yet=not_yet,
        ask_teacher=ask_teacher.replace("{var}", var),
        try_next=try_next,
    )
