from flask import Flask, request, render_template, session, redirect, url_for
from markupsafe import Markup, escape
import io
import random
import os
import tokenize

app = Flask(__name__)
# Random fallback is safe: it only logs out sessions on restart
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)

BLANK = "\x00"  # marker for a blank; can't appear in valid Python source
SKIP_BEFORE_DOCSTRING = {None, tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT}


def remove_comments_and_random_words(input_file, amount=10):
    """Strip comments/docstrings and blank `amount` random names/numbers.

    Returns (code with BLANK markers, answers in document order)."""
    code = input_file.read().decode("utf-8")
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(code).readline))
    except (tokenize.TokenError, SyntaxError) as e:
        raise ValueError(f"Could not parse the file as Python: {e}")

    lines = code.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    pos = lambda rc: offsets[rc[0] - 1] + rc[1]

    removed, candidates = [], []
    prev = None
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            removed.append(tok)
        elif tok.type == tokenize.STRING and prev in SKIP_BEFORE_DOCSTRING:
            removed.append(tok)  # docstring / bare string statement
        elif tok.type in (tokenize.NAME, tokenize.NUMBER):
            candidates.append(tok)
        if tok.type not in (tokenize.COMMENT, tokenize.NL):
            prev = tok.type

    if len(candidates) < amount:
        raise ValueError(f"The code has fewer than {amount} words that can be replaced.")

    blanked = random.sample(candidates, amount)
    edits = [(t, "") for t in removed] + [(t, BLANK) for t in blanked]
    for tok, repl in sorted(edits, key=lambda e: e[0].start, reverse=True):
        code = code[: pos(tok.start)] + repl + code[pos(tok.end):]

    answers = [t.string for t in sorted(blanked, key=lambda t: t.start)]
    return code, answers

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        # Clear the session to avoid old data conflicts
        session.clear()

        uploaded_file = request.files["file"]
        if uploaded_file.filename == "":
            return "No file selected.", 400

        try:
            processed_code, original_words = remove_comments_and_random_words(uploaded_file.stream)

            # Store data in session for use in quiz
            session["processed_code"] = processed_code
            session["original_words"] = original_words

            return redirect(url_for("quiz"))

        except Exception as e:
            return str(e), 500

    return render_template("index.html")


    return render_template("index.html")

@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    processed_code = session.get("processed_code")
    original_words = session.get("original_words")

    if not processed_code or not original_words:
        return redirect(url_for("index"))

    if request.method == "POST":
        user_answers = request.form.getlist("answer")
        correct_count = 0

        # Compare user answers with original words (strip whitespace + ignore case)
        for user_answer, correct_answer in zip(user_answers, original_words):
            if user_answer.strip().lower() == correct_answer.strip().lower():
                correct_count += 1

        # Store the score in session so it can be accessed on the result page
        session["score"] = f"You got {correct_count}/{len(original_words)} correct!"

        return redirect(url_for("result"))

    # Escape the code first so `<` etc. can't eat inputs and misalign the answers
    code_html = Markup(str(escape(processed_code)).replace(
        BLANK, '<input type="text" name="answer" required autocomplete="off">'))

    return render_template("quiz.html", code_html=code_html)


@app.route("/result")
def result():
    score = session.get("score")
    if not score:
        return redirect(url_for("index"))

    return render_template("result.html", score=score)

if __name__ == "__main__":
    app.run(debug=True, port=5501)
