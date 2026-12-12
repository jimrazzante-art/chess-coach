import html
import shutil
from pathlib import Path
from datetime import datetime

import requests
import chess

import chess_feedback_bot as coach


# ============================================================
# CLOUD CHESS COACH
#
# Phase 6.1
#
# Chess.com
#     ↓
# GitHub Actions
#     ↓
# Stockfish
#     ↓
# Phase 4.2 coaching analysis
#     ↓
# Individual HTML report
#     ↓
# Mobile homepage
# ============================================================


USERNAME = coach.USERNAME

BASE_URL = "https://api.chess.com/pub"

SITE_FOLDER = Path("site")

GAMES_FOLDER = SITE_FOLDER / "games"

INDEX_FILE = SITE_FOLDER / "index.html"


# ============================================================
# CHESS.COM
# ============================================================

def get_json(url):

    headers = {
        "User-Agent":
            "PersonalChessCoach/2.0"
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    return response.json()


def get_latest_game():

    archive_url = (
        f"{BASE_URL}/player/"
        f"{USERNAME}/games/archives"
    )

    archive_data = get_json(
        archive_url
    )

    archives = archive_data.get(
        "archives",
        []
    )

    if not archives:

        raise ValueError(
            "No Chess.com archives found."
        )

    latest_archive = archives[-1]

    game_data = get_json(
        latest_archive
    )

    games = game_data.get(
        "games",
        []
    )

    for game in reversed(games):

        if (
            game.get("end_time")
            and
            game.get("pgn")
        ):

            return game

    raise ValueError(
        "No completed game found."
    )


# ============================================================
# GAME ID
# ============================================================

def get_game_id(game):

    game_url = game.get(
        "url",
        ""
    )

    if game_url:

        return (
            game_url
            .rstrip("/")
            .split("/")[-1]
        )

    return str(
        game.get(
            "end_time",
            "unknown"
        )
    )


# ============================================================
# STOCKFISH
# ============================================================

def find_stockfish():

    stockfish_path = shutil.which(
        "stockfish"
    )

    if stockfish_path:

        return stockfish_path

    possible_paths = [

        "/usr/games/stockfish",

        "/usr/bin/stockfish"
    ]

    for path in possible_paths:

        if Path(path).exists():

            return path

    raise FileNotFoundError(
        "Stockfish executable "
        "could not be found."
    )


# ============================================================
# ANALYZE GAME + BUILD PHASE 4 REPORT
# ============================================================

def build_game_report(
    game_data,
    stockfish_path
):

    print(
        "Parsing PGN..."
    )

    game = coach.parse_pgn(
        game_data["pgn"]
    )

    player_color = (
        coach.determine_player_color(
            game_data
        )
    )

    print(
        "Starting Stockfish..."
    )

    engine = (
        chess.engine
        .SimpleEngine
        .popen_uci(
            stockfish_path
        )
    )

    try:

        print(
            "Running coaching analysis..."
        )

        moments = coach.analyze_game(
            game,
            engine,
            player_color
        )

    finally:

        engine.quit()

    print(
        "Building Phase 4 report..."
    )

    report_html = coach.build_report(
        game_data,
        moments,
        player_color
    )

    game_id = get_game_id(
        game_data
    )

    GAMES_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        GAMES_FOLDER
        / f"{game_id}.html"
    )

    report_path.write_text(
        report_html,
        encoding="utf-8"
    )

    return (
        game_id,
        report_path,
        moments
    )


# ============================================================
# HOMEPAGE
# ============================================================

def build_homepage(
    game_data,
    game_id,
    moments
):

    SITE_FOLDER.mkdir(
        exist_ok=True
    )

    player_color = (
        coach.determine_player_color(
            game_data
        )
    )

    if player_color == chess.WHITE:

        player = game_data.get(
            "white",
            {}
        )

        opponent = game_data.get(
            "black",
            {}
        )

        color_name = "White"

    else:

        player = game_data.get(
            "black",
            {}
        )

        opponent = game_data.get(
            "white",
            {}
        )

        color_name = "Black"

    opponent_name = opponent.get(
        "username",
        "Unknown"
    )

    opponent_rating = opponent.get(
        "rating",
        "?"
    )

    player_rating = player.get(
        "rating",
        "?"
    )

    result_text = (
        player.get(
            "result",
            "Unknown"
        )
        .replace("_", " ")
        .title()
    )

    end_time = game_data.get(
        "end_time"
    )

    if end_time:

        finished = (
            datetime
            .fromtimestamp(
                end_time
            )
            .strftime(
                "%B %d, %Y"
            )
        )

    else:

        finished = "Unknown"

    # --------------------------------------------------------
    # ERROR COUNTS
    # --------------------------------------------------------

    inaccuracies = sum(
        1
        for moment in moments
        if (
            moment["classification"]
            == "INACCURACY"
        )
    )

    mistakes = sum(
        1
        for moment in moments
        if (
            moment["classification"]
            == "MISTAKE"
        )
    )

    blunders = sum(
        1
        for moment in moments
        if (
            moment["classification"]
            == "BLUNDER"
        )
    )

    report_url = (
        f"games/{game_id}.html"
    )

    page = f"""
<!DOCTYPE html>

<html lang="en">

<head>

<meta charset="UTF-8">

<meta
    name="viewport"
    content="width=device-width, initial-scale=1.0"
>

<title>
    My Chess Coach
</title>


<style>

:root {{
    --page: #eef2f6;
    --card: #ffffff;
    --text: #17212b;
    --muted: #647180;
    --blue: #215d91;
    --green: #157347;
    --orange: #b54708;
    --red: #b42318;
    --line: #d8e0e8;
}}

* {{
    box-sizing: border-box;
}}

body {{
    margin: 0;
    padding: 16px;

    background:
        var(--page);

    color:
        var(--text);

    font-family:
        "Segoe UI",
        Arial,
        sans-serif;
}}

.page {{
    max-width: 760px;

    margin:
        20px auto;
}}

.hero {{
    padding: 28px;

    color: white;

    border-radius: 18px;

    background:
        linear-gradient(
            135deg,
            #142c4c,
            #235d8c
        );
}}

.hero h1 {{
    margin:
        0 0 8px;

    font-size:
        clamp(
            30px,
            8vw,
            44px
        );
}}

.hero p {{
    margin: 0;

    color:
        #dceaf5;
}}

.card {{
    margin-top: 18px;

    padding: 22px;

    border-radius: 16px;

    background:
        var(--card);

    box-shadow:
        0 8px 25px
        rgba(24,39,58,.08);
}}

.eyebrow {{
    color:
        var(--blue);

    font-size:
        12px;

    font-weight:
        800;

    letter-spacing:
        .1em;

    text-transform:
        uppercase;
}}

h2 {{
    margin:
        4px 0 4px;

    font-size: 28px;
}}

.rating {{
    color:
        var(--muted);
}}

.summary {{
    display: grid;

    grid-template-columns:
        repeat(
            3,
            1fr
        );

    gap: 8px;

    margin-top: 18px;
}}

.metric {{
    padding: 12px;

    text-align: center;

    border-radius: 10px;

    background:
        #f7f9fb;
}}

.metric strong {{
    display: block;

    font-size: 25px;
}}

.metric span {{
    color:
        var(--muted);

    font-size: 11px;

    text-transform:
        uppercase;
}}

.inaccuracy strong {{
    color:
        var(--orange);
}}

.mistake strong,
.blunder strong {{
    color:
        var(--red);
}}

.details {{
    margin-top: 18px;

    border-top:
        1px solid
        var(--line);
}}

.detail {{
    display: flex;

    justify-content:
        space-between;

    gap: 14px;

    padding:
        10px 0;

    border-bottom:
        1px solid
        var(--line);
}}

.detail span {{
    color:
        var(--muted);
}}

.button {{
    display: block;

    margin-top: 20px;

    padding: 15px;

    color: white;

    text-align: center;

    text-decoration: none;

    border-radius: 10px;

    background:
        var(--blue);

    font-weight:
        800;
}}

.secondary {{
    background:
        #425466;
}}

.status {{
    margin-top: 18px;

    padding: 14px;

    border-left:
        5px solid
        var(--green);

    border-radius: 8px;

    background:
        #edf9f2;
}}

@media (
    max-width: 520px
) {{

    body {{
        padding: 9px;
    }}

    .hero,
    .card {{
        padding: 19px;
    }}

    .detail {{
        flex-direction:
            column;

        gap: 2px;
    }}

}}

</style>

</head>


<body>

<main class="page">


<header class="hero">

    <h1>
        My Chess Coach
    </h1>

    <p>
        Your post-game analysis
        is ready.
    </p>

</header>


<section class="card">


<div class="eyebrow">
    Latest analyzed game
</div>


<h2>
    vs.
    {html.escape(
        str(
            opponent_name
        )
    )}
</h2>


<div class="rating">

    Your rating:
    {html.escape(
        str(
            player_rating
        )
    )}

    ·

    Opponent:
    {html.escape(
        str(
            opponent_rating
        )
    )}

</div>


<div class="summary">


<div class="metric inaccuracy">

    <strong>
        {inaccuracies}
    </strong>

    <span>
        Inaccuracies
    </span>

</div>


<div class="metric mistake">

    <strong>
        {mistakes}
    </strong>

    <span>
        Mistakes
    </span>

</div>


<div class="metric blunder">

    <strong>
        {blunders}
    </strong>

    <span>
        Blunders
    </span>

</div>


</div>


<div class="details">


<div class="detail">

    <span>
        Color
    </span>

    <strong>
        {color_name}
    </strong>

</div>


<div class="detail">

    <span>
        Result
    </span>

    <strong>
        {html.escape(
            result_text
        )}
    </strong>

</div>


<div class="detail">

    <span>
        Date
    </span>

    <strong>
        {html.escape(
            finished
        )}
    </strong>

</div>


</div>


<a
    class="button"
    href="{html.escape(
        report_url
    )}"
>
    View Coaching Report
</a>


<a
    class="button secondary"
    href="{html.escape(
        game_data.get(
            "url",
            "#"
        )
    )}"
>
    Open Original Game
</a>


<div class="status">

    <strong>
        Cloud Stockfish analysis complete.
    </strong>

    <br>

    The report was generated
    automatically by your
    post-game coach.

</div>


</section>


</main>

</body>

</html>
"""

    INDEX_FILE.write_text(
        page,
        encoding="utf-8"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print(
        "Cloud Chess Coach Phase 6.1"
    )

    game_data = (
        get_latest_game()
    )

    game_id = get_game_id(
        game_data
    )

    print(
        "Game ID:",
        game_id
    )

    stockfish_path = (
        find_stockfish()
    )

    print(
        "Stockfish:",
        stockfish_path
    )

    (
        game_id,
        report_path,
        moments
    ) = build_game_report(
        game_data,
        stockfish_path
    )

    build_homepage(
        game_data,
        game_id,
        moments
    )

    print(
        "Report created:",
        report_path
    )

    print(
        "Homepage updated."
    )


if __name__ == "__main__":

    main()
