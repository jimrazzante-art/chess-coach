import html
from pathlib import Path
from datetime import datetime

import requests


# ============================================================
# CLOUD CHESS COACH
#
# Initial cloud test:
#   1. Connect to Chess.com
#   2. Find newest completed game
#   3. Generate site/index.html
#
# No Stockfish yet.
# ============================================================


USERNAME = "Uncle_Robot"

BASE_URL = "https://api.chess.com/pub"

SITE_FOLDER = Path("site")
INDEX_FILE = SITE_FOLDER / "index.html"


# ============================================================
# CHESS.COM API
# ============================================================

def get_json(url):

    headers = {
        "User-Agent": "PersonalChessCoach/1.0"
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    return response.json()


def get_latest_archive():

    url = (
        f"{BASE_URL}/player/"
        f"{USERNAME}/games/archives"
    )

    data = get_json(url)

    archives = data.get(
        "archives",
        []
    )

    if not archives:

        raise ValueError(
            f"No Chess.com game archives "
            f"found for {USERNAME}."
        )

    return archives[-1]


def get_latest_game():

    archive_url = get_latest_archive()

    data = get_json(
        archive_url
    )

    games = data.get(
        "games",
        []
    )

    if not games:

        raise ValueError(
            "No games were found in "
            "the latest Chess.com archive."
        )

    for game in reversed(games):

        if (
            game.get("end_time")
            and game.get("pgn")
        ):

            return game

    raise ValueError(
        "No completed game with PGN "
        "was found."
    )


# ============================================================
# PLAYER INFORMATION
# ============================================================

def get_player_color(game):

    white_name = (
        game
        .get("white", {})
        .get("username", "")
    )

    black_name = (
        game
        .get("black", {})
        .get("username", "")
    )

    if (
        white_name.lower()
        == USERNAME.lower()
    ):

        return "White"

    if (
        black_name.lower()
        == USERNAME.lower()
    ):

        return "Black"

    return "Unknown"


def get_opponent(game):

    player_color = get_player_color(
        game
    )

    if player_color == "White":

        return game.get(
            "black",
            {}
        )

    if player_color == "Black":

        return game.get(
            "white",
            {}
        )

    return {}


def get_player(game):

    player_color = get_player_color(
        game
    )

    if player_color == "White":

        return game.get(
            "white",
            {}
        )

    if player_color == "Black":

        return game.get(
            "black",
            {}
        )

    return {}


# ============================================================
# RESULT
# ============================================================

def readable_result(result):

    result_map = {

        "win":
            "Win",

        "checkmated":
            "Checkmated",

        "timeout":
            "Lost on time",

        "resigned":
            "Resigned",

        "stalemate":
            "Draw by stalemate",

        "agreed":
            "Draw",

        "repetition":
            "Draw by repetition",

        "insufficient":
            "Draw by insufficient material",

        "50move":
            "Draw by 50-move rule"
    }

    return result_map.get(
        result,
        result.replace("_", " ").title()
    )


# ============================================================
# GENERATE HOMEPAGE
# ============================================================

def build_homepage(game):

    SITE_FOLDER.mkdir(
        exist_ok=True
    )

    player = get_player(
        game
    )

    opponent = get_opponent(
        game
    )

    player_color = get_player_color(
        game
    )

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

    result = readable_result(
        player.get(
            "result",
            "unknown"
        )
    )

    game_url = game.get(
        "url",
        "#"
    )

    time_control = game.get(
        "time_control",
        "Unknown"
    )

    end_time = game.get(
        "end_time"
    )

    if end_time:

        finished = datetime.fromtimestamp(
            end_time
        ).strftime(
            "%B %d, %Y at %I:%M %p UTC"
        )

    else:

        finished = "Unknown"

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
            --line: #d8e0e8;
        }}

        * {{
            box-sizing: border-box;
        }}

        body {{
            margin: 0;
            padding: 18px;
            background: var(--page);
            color: var(--text);
            font-family:
                "Segoe UI",
                Arial,
                sans-serif;
        }}

        .page {{
            max-width: 760px;
            margin: 20px auto;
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
            margin: 0 0 8px;
            font-size: 36px;
        }}

        .hero p {{
            margin: 0;
            color: #dceaf5;
        }}

        .card {{
            margin-top: 18px;
            padding: 22px;
            border-radius: 16px;
            background: var(--card);
            box-shadow:
                0 8px 25px
                rgba(24,39,58,.08);
        }}

        .eyebrow {{
            color: var(--blue);
            font-size: 12px;
            font-weight: 800;
            letter-spacing: .1em;
            text-transform: uppercase;
        }}

        h2 {{
            margin: 4px 0 16px;
        }}

        .opponent {{
            font-size: 24px;
            font-weight: 800;
        }}

        .rating {{
            color: var(--muted);
            font-weight: 500;
        }}

        .result {{
            display: inline-block;
            margin-top: 12px;
            padding: 6px 10px;
            color: white;
            border-radius: 999px;
            background: var(--green);
            font-size: 13px;
            font-weight: 800;
        }}

        .details {{
            margin-top: 18px;
            border-top:
                1px solid var(--line);
        }}

        .detail {{
            display: flex;
            justify-content: space-between;
            gap: 15px;
            padding: 10px 0;
            border-bottom:
                1px solid var(--line);
        }}

        .detail span {{
            color: var(--muted);
        }}

        .button {{
            display: block;
            margin-top: 20px;
            padding: 14px;
            color: white;
            text-align: center;
            text-decoration: none;
            border-radius: 10px;
            background: var(--blue);
            font-weight: 800;
        }}

        .status {{
            margin-top: 18px;
            padding: 15px;
            border-left:
                5px solid var(--green);
            border-radius: 8px;
            background: #edf9f2;
        }}

        @media (
            max-width: 500px
        ) {{

            body {{
                padding: 10px;
            }}

            .hero {{
                padding: 22px;
            }}

            .hero h1 {{
                font-size: 30px;
            }}

            .detail {{
                flex-direction: column;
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
                Personal post-game analysis
                and learning tracker.
            </p>

        </header>


        <section class="card">

            <div class="eyebrow">
                Latest completed game
            </div>

            <h2>
                vs.
                {html.escape(str(opponent_name))}
            </h2>

            <div class="opponent">

                {html.escape(str(opponent_name))}

                <span class="rating">
                    ({html.escape(str(opponent_rating))})
                </span>

            </div>

            <div class="result">
                {html.escape(result)}
            </div>


            <div class="details">

                <div class="detail">

                    <span>
                        Your color
                    </span>

                    <strong>
                        {html.escape(player_color)}
                    </strong>

                </div>


                <div class="detail">

                    <span>
                        Your rating
                    </span>

                    <strong>
                        {html.escape(str(player_rating))}
                    </strong>

                </div>


                <div class="detail">

                    <span>
                        Time control
                    </span>

                    <strong>
                        {html.escape(str(time_control))}
                    </strong>

                </div>


                <div class="detail">

                    <span>
                        Finished
                    </span>

                    <strong>
                        {html.escape(finished)}
                    </strong>

                </div>

            </div>


            <a
                class="button"
                href="{html.escape(game_url)}"
            >
                Open Game on Chess.com
            </a>


            <div class="status">

                <strong>
                    Chess.com cloud connection successful.
                </strong>

                <br>

                Stockfish analysis will be added
                in the next stage.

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
        "Cloud Chess Coach"
    )

    print(
        "Connecting to Chess.com..."
    )

    game = get_latest_game()

    opponent = get_opponent(
        game
    )

    print(
        "Latest game found against:",
        opponent.get(
            "username",
            "Unknown"
        )
    )

    build_homepage(
        game
    )

    print(
        "site/index.html generated successfully."
    )


if __name__ == "__main__":

    main()
