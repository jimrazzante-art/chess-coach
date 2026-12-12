import os
import html
import webbrowser
from pathlib import Path
from io import StringIO

import requests
import chess
import chess.pgn
import chess.engine
import chess.svg


# ============================================================
# CHESS FEEDBACK BOT
# Phase 4.2
#
# Features:
#   - Retrieve latest completed Chess.com game
#   - Analyze game with Stockfish
#   - Find the player's biggest mistakes
#   - Show position before the move
#   - Show played move with red arrow
#   - Show Stockfish recommendation with green arrow
#   - Show Stockfish principal variation
#   - Detect concrete checks, captures, and material changes
#   - Generate evidence-based coaching explanations
#   - Create a dynamic glossary using only terms in the report
#   - Generate an HTML coaching report
# ============================================================


# ============================================================
# USER SETTINGS
# ============================================================

USERNAME = "Uncle_Robot"

STOCKFISH_PATH = (
    r"C:\Users\jimra\OneDrive\Documents\Chess\stockfish"
    r"\stockfish-windows-x86-64-universal.exe"
)

BASE_URL = "https://api.chess.com/pub"

ANALYSIS_DEPTH = 15

MAX_COACHING_MOMENTS = 3

# Six plies is approximately three moves by each side.
PV_MAX_PLIES = 6

REPORT_FILENAME = "chess_report.html"


# ============================================================
# CUSTOM MOVE CLASSIFICATIONS
#
# These are OUR bot's classifications.
# They are NOT Chess.com's classifications.
#
# Values are measured in pawns of engine evaluation.
# ============================================================

INACCURACY_THRESHOLD = 0.50
MISTAKE_THRESHOLD = 1.00
BLUNDER_THRESHOLD = 2.00


# ============================================================
# MATERIAL VALUES
#
# Conventional simplified teaching values.
#
# These DO NOT replace Stockfish evaluation.
# ============================================================

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0
}


# ============================================================
# GLOSSARY DEFINITIONS
#
# Only terms actually used in the generated coaching report
# will appear in the glossary.
# ============================================================

GLOSSARY_DEFINITIONS = {

    "Stockfish": (
        "The chess engine used by this project to evaluate "
        "positions and recommend moves."
    ),

    "evaluation": (
        "Stockfish's numerical assessment of a chess position. "
        "In this report, a positive value favors White and a "
        "negative value favors Black."
    ),

    "evaluation loss": (
        "The amount by which a move worsened the position for "
        "the player who made the move, according to Stockfish."
    ),

    "inaccuracy": (
        "This bot's label for a move losing at least 0.50 pawn "
        "of evaluation but less than 1.00 pawn."
    ),

    "mistake": (
        "This bot's label for a move losing at least 1.00 pawn "
        "of evaluation but less than 2.00 pawns."
    ),

    "blunder": (
        "This bot's label for a move losing at least 2.00 pawns "
        "of evaluation."
    ),

    "principal variation": (
        "The sequence of moves Stockfish currently considers "
        "the strongest continuation from a chess position."
    ),

    "forcing move": (
        "A move, commonly a check or capture, that sharply "
        "limits the opponent's reasonable responses."
    ),

    "capture": (
        "A move that removes an opposing piece or pawn from "
        "the board."
    ),

    "check": (
        "A direct attack on the opposing king. The player in "
        "check must respond immediately."
    ),

    "material": (
        "The pieces and pawns each player has remaining. "
        "This report uses simplified teaching values of pawn 1, "
        "knight 3, bishop 3, rook 5, and queen 9 when describing "
        "material changes."
    )
}


# ============================================================
# CHESS.COM API
# ============================================================

def get_json(url):

    headers = {
        "User-Agent": "ChessFeedbackBot/4.2"
    }

    response = requests.get(
        url,
        headers=headers,
        timeout=15
    )

    response.raise_for_status()

    return response.json()


def get_latest_archive(username):

    url = f"{BASE_URL}/player/{username}/games/archives"

    data = get_json(url)

    archives = data.get("archives", [])

    if not archives:
        raise ValueError(
            f"No Chess.com archives found for {username}."
        )

    return archives[-1]


def get_latest_completed_game(username):

    archive_url = get_latest_archive(username)

    data = get_json(archive_url)

    games = data.get("games", [])

    if not games:
        raise ValueError(
            "No games were found in the latest archive."
        )

    for game_data in reversed(games):

        if (
            game_data.get("end_time")
            and game_data.get("pgn")
        ):
            return game_data

    raise ValueError(
        "No completed game with PGN was found."
    )


# ============================================================
# PGN
# ============================================================

def parse_pgn(pgn_text):

    game = chess.pgn.read_game(
        StringIO(pgn_text)
    )

    if game is None:
        raise ValueError(
            "python-chess could not parse the PGN."
        )

    return game


# ============================================================
# PLAYER INFORMATION
# ============================================================

def determine_player_color(game_data):

    white_name = (
        game_data
        .get("white", {})
        .get("username", "")
    )

    black_name = (
        game_data
        .get("black", {})
        .get("username", "")
    )

    requested_name = USERNAME.lower()

    if white_name.lower() == requested_name:
        return chess.WHITE

    if black_name.lower() == requested_name:
        return chess.BLACK

    raise ValueError(
        f"{USERNAME} was not found as White or Black."
    )


def get_player_name(game_data, color):

    key = (
        "white"
        if color == chess.WHITE
        else "black"
    )

    return (
        game_data
        .get(key, {})
        .get("username", "Unknown")
    )


def get_opponent_name(game_data, player_color):

    key = (
        "black"
        if player_color == chess.WHITE
        else "white"
    )

    return (
        game_data
        .get(key, {})
        .get("username", "Unknown")
    )


# ============================================================
# STOCKFISH SCORE FUNCTIONS
# ============================================================

def score_to_pawns(score):
    """
    Convert Stockfish score into pawns from White's perspective.
    """

    if score is None:
        return None

    white_score = score.white()

    cp = white_score.score(
        mate_score=100000
    )

    if cp is None:
        return None

    return cp / 100.0


def format_eval(value):

    if value is None:
        return "Unavailable"

    if value >= 999:
        return "White has forced mate"

    if value <= -999:
        return "Black has forced mate"

    return f"{value:+.2f}"


def calculate_player_loss(
    before_score,
    after_score,
    moving_color
):

    if (
        before_score is None
        or after_score is None
    ):
        return None

    if moving_color == chess.WHITE:

        loss = (
            before_score
            - after_score
        )

    else:

        loss = (
            after_score
            - before_score
        )

    return max(
        0.0,
        loss
    )


def classify_move(loss):

    if loss is None:
        return "UNKNOWN"

    if loss >= BLUNDER_THRESHOLD:
        return "BLUNDER"

    if loss >= MISTAKE_THRESHOLD:
        return "MISTAKE"

    if loss >= INACCURACY_THRESHOLD:
        return "INACCURACY"

    return "OK"


# ============================================================
# STOCKFISH POSITION ANALYSIS
# ============================================================

def analyze_position(engine, board):

    information = engine.analyse(
        board,
        chess.engine.Limit(
            depth=ANALYSIS_DEPTH
        )
    )

    evaluation = score_to_pawns(
        information.get("score")
    )

    principal_variation = information.get(
        "pv",
        []
    )

    best_move = (
        principal_variation[0]
        if principal_variation
        else None
    )

    return {
        "evaluation": evaluation,
        "best_move": best_move,
        "pv": principal_variation
    }


def principal_variation_to_san(
    board,
    variation,
    max_plies=6
):

    temporary_board = board.copy()

    san_moves = []

    for move in variation[:max_plies]:

        if move not in temporary_board.legal_moves:
            break

        move_number = temporary_board.fullmove_number

        if temporary_board.turn == chess.WHITE:
            prefix = f"{move_number}."
        else:
            prefix = f"{move_number}..."

        san = temporary_board.san(
            move
        )

        san_moves.append(
            f"{prefix}{san}"
        )

        temporary_board.push(
            move
        )

    return " ".join(
        san_moves
    )


# ============================================================
# MATERIAL ANALYSIS
# ============================================================

def piece_name(piece):

    if piece is None:
        return "piece"

    names = {
        chess.PAWN: "pawn",
        chess.KNIGHT: "knight",
        chess.BISHOP: "bishop",
        chess.ROOK: "rook",
        chess.QUEEN: "queen",
        chess.KING: "king"
    }

    return names.get(
        piece.piece_type,
        "piece"
    )


def material_value(board, color):

    total = 0

    for piece_type, value in PIECE_VALUES.items():

        number_of_pieces = len(
            board.pieces(
                piece_type,
                color
            )
        )

        total += (
            number_of_pieces
            * value
        )

    return total


def material_balance_for_player(
    board,
    player_color
):

    player_total = material_value(
        board,
        player_color
    )

    opponent_total = material_value(
        board,
        not player_color
    )

    return (
        player_total
        - opponent_total
    )


# ============================================================
# MOVE FEATURE DETECTION
# ============================================================

def describe_move_features(
    board,
    move
):

    features = {
        "is_capture": False,
        "captured_piece": None,
        "captured_piece_name": None,
        "captured_value": 0,
        "gives_check": False,
        "is_promotion": False,
        "promotion_piece": None,
        "is_castling": False
    }

    if (
        move is None
        or move not in board.legal_moves
    ):
        return features

    # --------------------------------------------------------
    # CAPTURE
    # --------------------------------------------------------

    is_capture = board.is_capture(
        move
    )

    features[
        "is_capture"
    ] = is_capture

    if is_capture:

        captured_piece = board.piece_at(
            move.to_square
        )

        # En passant has no piece on the destination square.
        if (
            captured_piece is None
            and board.is_en_passant(move)
        ):

            captured_square = chess.square(
                chess.square_file(
                    move.to_square
                ),
                chess.square_rank(
                    move.from_square
                )
            )

            captured_piece = board.piece_at(
                captured_square
            )

        features[
            "captured_piece"
        ] = captured_piece

        features[
            "captured_piece_name"
        ] = piece_name(
            captured_piece
        )

        if captured_piece is not None:

            features[
                "captured_value"
            ] = PIECE_VALUES.get(
                captured_piece.piece_type,
                0
            )

    # --------------------------------------------------------
    # CHECK
    # --------------------------------------------------------

    features[
        "gives_check"
    ] = board.gives_check(
        move
    )

    # --------------------------------------------------------
    # CASTLING
    # --------------------------------------------------------

    features[
        "is_castling"
    ] = board.is_castling(
        move
    )

    # --------------------------------------------------------
    # PROMOTION
    # --------------------------------------------------------

    if move.promotion is not None:

        features[
            "is_promotion"
        ] = True

        promotion_piece = chess.Piece(
            move.promotion,
            board.turn
        )

        features[
            "promotion_piece"
        ] = piece_name(
            promotion_piece
        )

    return features


# ============================================================
# CONTINUATION EVIDENCE
# ============================================================

def analyze_continuation_evidence(
    starting_board,
    principal_variation,
    reviewed_player_color,
    max_plies=6
):

    board = starting_board.copy()

    events = []

    starting_balance = (
        material_balance_for_player(
            board,
            reviewed_player_color
        )
    )

    for ply_index, move in enumerate(
        principal_variation[:max_plies],
        start=1
    ):

        if move not in board.legal_moves:
            break

        moving_color = board.turn

        move_number = board.fullmove_number

        san = board.san(
            move
        )

        features = describe_move_features(
            board,
            move
        )

        event = {
            "ply": ply_index,
            "move_number": move_number,
            "san": san,
            "moving_color": moving_color,
            "is_capture":
                features["is_capture"],
            "captured_piece_name":
                features["captured_piece_name"],
            "captured_value":
                features["captured_value"],
            "gives_check":
                features["gives_check"]
        }

        events.append(
            event
        )

        board.push(
            move
        )

    ending_balance = (
        material_balance_for_player(
            board,
            reviewed_player_color
        )
    )

    material_change = (
        ending_balance
        - starting_balance
    )

    return {
        "events": events,
        "starting_material_balance":
            starting_balance,
        "ending_material_balance":
            ending_balance,
        "material_change":
            material_change
    }


def first_forcing_event(evidence):

    for event in evidence.get(
        "events",
        []
    ):

        if (
            event["gives_check"]
            or event["is_capture"]
        ):
            return event

    return None


def move_event_text(event):

    if event is None:
        return None

    san = event[
        "san"
    ]

    if (
        event["is_capture"]
        and event["gives_check"]
    ):

        captured_name = (
            event["captured_piece_name"]
            or "piece"
        )

        return (
            f"{san}, which captures a "
            f"{captured_name} and gives check"
        )

    if event["is_capture"]:

        captured_name = (
            event["captured_piece_name"]
            or "piece"
        )

        return (
            f"{san}, which captures a "
            f"{captured_name}"
        )

    if event["gives_check"]:

        return (
            f"{san}, which gives check"
        )

    return san


# ============================================================
# BOARD RENDERING
# ============================================================

def render_board(
    board,
    orientation,
    arrow_move=None,
    arrow_color=None
):

    arrows = []

    if (
        arrow_move is not None
        and arrow_color is not None
    ):

        arrows.append(
            chess.svg.Arrow(
                arrow_move.from_square,
                arrow_move.to_square,
                color=arrow_color
            )
        )

    check_square = None

    if board.is_check():

        check_square = board.king(
            board.turn
        )

    return chess.svg.board(
        board=board,
        orientation=orientation,
        check=check_square,
        arrows=arrows,
        size=420,
        coordinates=True,
        borders=True
    )


# ============================================================
# COACHING EXPLANATIONS
# ============================================================

def create_explanation(moment):

    glossary_terms = {
        "evaluation",
        "evaluation loss",
        "Stockfish",
        "principal variation"
    }

    classification = (
        moment["classification"]
        .lower()
    )

    if classification in GLOSSARY_DEFINITIONS:

        glossary_terms.add(
            classification
        )

    played_san = moment[
        "played_san"
    ]

    best_san = moment[
        "best_san"
    ]

    before_text = format_eval(
        moment["before_eval"]
    )

    after_text = format_eval(
        moment["after_eval"]
    )

    loss = moment[
        "loss"
    ]

    played_evidence = moment[
        "played_line_evidence"
    ]

    best_evidence = moment[
        "best_line_evidence"
    ]

    played_forcing_event = (
        first_forcing_event(
            played_evidence
        )
    )

    best_forcing_event = (
        first_forcing_event(
            best_evidence
        )
    )

    # --------------------------------------------------------
    # WHY THE PLAYED MOVE WAS HARMFUL
    # --------------------------------------------------------

    bad_sentences = [
        (
            f"{played_san} is classified by this bot as a "
            f"{classification} because the evaluation changed "
            f"from {before_text} to {after_text}, an evaluation "
            f"loss of approximately {loss:.2f} pawns."
        )
    ]

    if played_forcing_event is not None:

        glossary_terms.add(
            "forcing move"
        )

        description = move_event_text(
            played_forcing_event
        )

        if played_forcing_event[
            "is_capture"
        ]:

            glossary_terms.add(
                "capture"
            )

        if played_forcing_event[
            "gives_check"
        ]:

            glossary_terms.add(
                "check"
            )

        if played_forcing_event[
            "ply"
        ] == 1:

            bad_sentences.append(
                (
                    f"Stockfish's immediate response is "
                    f"{description}, giving the opponent a "
                    f"forcing reply right away."
                )
            )

        else:

            bad_sentences.append(
                (
                    f"In Stockfish's continuation, an important "
                    f"forcing move is {description}."
                )
            )

    played_material_change = (
        played_evidence[
            "material_change"
        ]
    )

    if played_material_change <= -1:

        glossary_terms.add(
            "material"
        )

        points = abs(
            played_material_change
        )

        bad_sentences.append(
            (
                f"Across the displayed continuation, the reviewed "
                f"player's approximate material balance falls by "
                f"{points:.0f} point"
                f"{'s' if points != 1 else ''}. "
                f"That provides concrete evidence that the line "
                f"allows material to be lost."
            )
        )

    elif played_forcing_event is None:

        bad_sentences.append(
            (
                "The short continuation does not show an immediate "
                "check or capture, so the disadvantage may involve "
                "a positional or longer tactical consequence beyond "
                "the limited line displayed here."
            )
        )

    why_bad = " ".join(
        bad_sentences
    )

    # --------------------------------------------------------
    # WHY STOCKFISH'S MOVE IS BETTER
    # --------------------------------------------------------

    if best_san:

        better_sentences = [
            (
                f"Stockfish prefers {best_san} from the original "
                f"position. The move avoids the large evaluation "
                f"drop caused by {played_san} and begins the "
                f"principal variation shown below."
            )
        ]

        best_features = moment[
            "best_move_features"
        ]

        feature_descriptions = []

        if best_features[
            "is_capture"
        ]:

            glossary_terms.add(
                "capture"
            )

            captured_name = (
                best_features[
                    "captured_piece_name"
                ]
                or "piece"
            )

            feature_descriptions.append(
                f"captures a {captured_name}"
            )

        if best_features[
            "gives_check"
        ]:

            glossary_terms.add(
                "check"
            )

            feature_descriptions.append(
                "gives check"
            )

        if best_features[
            "is_castling"
        ]:

            feature_descriptions.append(
                "castles the king"
            )

        if best_features[
            "is_promotion"
        ]:

            promotion_piece = (
                best_features[
                    "promotion_piece"
                ]
                or "piece"
            )

            feature_descriptions.append(
                f"promotes to a {promotion_piece}"
            )

        if feature_descriptions:

            better_sentences.append(
                (
                    "The recommended move immediately "
                    + " and ".join(
                        feature_descriptions
                    )
                    + "."
                )
            )

        if best_forcing_event is not None:

            description = move_event_text(
                best_forcing_event
            )

            if best_forcing_event[
                "is_capture"
            ]:

                glossary_terms.add(
                    "capture"
                )

            if best_forcing_event[
                "gives_check"
            ]:

                glossary_terms.add(
                    "check"
                )

            first_move_already_described = (
                best_forcing_event["ply"] == 1
                and (
                    best_features["is_capture"]
                    or best_features["gives_check"]
                )
            )

            if not first_move_already_described:

                better_sentences.append(
                    (
                        "The recommended continuation includes "
                        f"{description}."
                    )
                )

        best_material_change = (
            best_evidence[
                "material_change"
            ]
        )

        if best_material_change >= 1:

            glossary_terms.add(
                "material"
            )

            better_sentences.append(
                (
                    f"Across the displayed continuation, the "
                    f"reviewed player's approximate material "
                    f"balance improves by "
                    f"{best_material_change:.0f} point"
                    f"{'s' if best_material_change != 1 else ''}."
                )
            )

        elif (
            played_material_change <= -1
            and
            best_material_change
            > played_material_change
        ):

            glossary_terms.add(
                "material"
            )

            better_sentences.append(
                (
                    "Unlike the played continuation, the "
                    "recommended line preserves more material "
                    "over the moves displayed."
                )
            )

        why_better = " ".join(
            better_sentences
        )

    else:

        why_better = (
            "Stockfish did not return a usable alternative "
            "move for this position."
        )

    # --------------------------------------------------------
    # LESSON TO REMEMBER
    # --------------------------------------------------------

    if (
        played_forcing_event is not None
        and played_forcing_event["is_capture"]
        and played_forcing_event["gives_check"]
    ):

        lesson = (
            "Before committing to a move, check whether the "
            "opponent has a capture that also gives check. "
            "Moves that combine multiple threats deserve "
            "immediate attention."
        )

    elif (
        played_forcing_event is not None
        and played_forcing_event["is_capture"]
    ):

        lesson = (
            "Before playing your intended move, examine every "
            "legal capture available to the opponent, especially "
            "captures of valuable pieces."
        )

    elif (
        played_forcing_event is not None
        and played_forcing_event["gives_check"]
    ):

        lesson = (
            "Before committing to a move, examine every check "
            "available to the opponent and make sure your king "
            "can respond safely."
        )

    elif played_material_change <= -1:

        lesson = (
            "Before making the move, count the material that can "
            "be captured during the next few forcing exchanges."
        )

    else:

        lesson = (
            "Before committing to the move, compare the "
            "opponent's strongest checks, captures, and direct "
            "threats."
        )

    return (
        why_bad,
        why_better,
        lesson,
        glossary_terms
    )


# ============================================================
# FULL GAME ANALYSIS
# ============================================================

def analyze_game(
    game,
    engine,
    player_color
):

    board = game.board()

    moments = []

    all_moves = list(
        game.mainline_moves()
    )

    total_plies = len(
        all_moves
    )

    for ply_index, played_move in enumerate(
        all_moves,
        start=1
    ):

        moving_color = board.turn

        move_number = board.fullmove_number

        played_san = board.san(
            played_move
        )

        move_label = (
            f"{move_number}."
            if moving_color == chess.WHITE
            else f"{move_number}..."
        )

        print(
            f"Analyzing "
            f"{move_label}{played_san} "
            f"({ply_index}/{total_plies})"
        )

        # ----------------------------------------------------
        # POSITION BEFORE ACTUAL MOVE
        # ----------------------------------------------------

        board_before = board.copy()

        original_analysis = analyze_position(
            engine,
            board_before
        )

        original_eval = original_analysis[
            "evaluation"
        ]

        best_move = original_analysis[
            "best_move"
        ]

        best_pv = original_analysis[
            "pv"
        ]

        best_san = None

        if (
            best_move is not None
            and best_move in board_before.legal_moves
        ):

            best_san = board_before.san(
                best_move
            )

        best_line = (
            principal_variation_to_san(
                board_before,
                best_pv,
                PV_MAX_PLIES
            )
        )

        # ----------------------------------------------------
        # BEST MOVE FEATURES
        # ----------------------------------------------------

        best_move_features = describe_move_features(
            board_before,
            best_move
        )

        # ----------------------------------------------------
        # EVIDENCE FOR STOCKFISH'S RECOMMENDED LINE
        # ----------------------------------------------------

        best_line_evidence = (
            analyze_continuation_evidence(
                starting_board=board_before,
                principal_variation=best_pv,
                reviewed_player_color=player_color,
                max_plies=PV_MAX_PLIES
            )
        )

        # ----------------------------------------------------
        # PLAY ACTUAL GAME MOVE
        # ----------------------------------------------------

        board.push(
            played_move
        )

        board_after = board.copy()

        # ----------------------------------------------------
        # ANALYZE AFTER ACTUAL MOVE
        # ----------------------------------------------------

        after_analysis = analyze_position(
            engine,
            board_after
        )

        after_eval = after_analysis[
            "evaluation"
        ]

        played_move_pv = after_analysis[
            "pv"
        ]

        # ----------------------------------------------------
        # EVIDENCE FOR ACTUAL CONTINUATION
        # ----------------------------------------------------

        played_line_evidence = (
            analyze_continuation_evidence(
                starting_board=board_after,
                principal_variation=played_move_pv,
                reviewed_player_color=player_color,
                max_plies=PV_MAX_PLIES
            )
        )

        # ----------------------------------------------------
        # EVALUATION LOSS
        # ----------------------------------------------------

        loss = calculate_player_loss(
            original_eval,
            after_eval,
            moving_color
        )

        classification = classify_move(
            loss
        )

        moment = {

            "move_number":
                move_number,

            "move_label":
                move_label,

            "moving_color":
                moving_color,

            "played_move":
                played_move,

            "played_san":
                played_san,

            "best_move":
                best_move,

            "best_san":
                best_san,

            "best_line":
                best_line,

            "before_eval":
                original_eval,

            "after_eval":
                after_eval,

            "loss":
                loss,

            "classification":
                classification,

            "board_before":
                board_before,

            "board_after":
                board_after,

            "played_line_evidence":
                played_line_evidence,

            "best_line_evidence":
                best_line_evidence,

            "best_move_features":
                best_move_features
        }

        moments.append(
            moment
        )

    # --------------------------------------------------------
    # ONLY REVIEW THE USER'S SIGNIFICANT MOVES
    # --------------------------------------------------------

    player_mistakes = [

        moment

        for moment in moments

        if (
            moment["moving_color"] == player_color
            and
            moment["loss"] is not None
            and
            moment["loss"] >= INACCURACY_THRESHOLD
        )
    ]

    player_mistakes.sort(
        key=lambda item:
            item["loss"],
        reverse=True
    )

    return player_mistakes[
        :MAX_COACHING_MOMENTS
    ]


# ============================================================
# HTML COACHING MOMENT
# ============================================================

def classification_css_class(
    classification
):

    return classification.lower()


def create_moment_html(
    moment,
    orientation,
    moment_number
):

    # --------------------------------------------------------
    # THREE BOARD VIEWS
    # --------------------------------------------------------

    position_svg = render_board(
        board=moment["board_before"],
        orientation=orientation
    )

    played_svg = render_board(
        board=moment["board_before"],
        orientation=orientation,
        arrow_move=moment["played_move"],
        arrow_color="red"
    )

    best_svg = render_board(
        board=moment["board_before"],
        orientation=orientation,
        arrow_move=moment["best_move"],
        arrow_color="green"
    )

    # --------------------------------------------------------
    # COACHING TEXT
    # --------------------------------------------------------

    (
        why_bad,
        why_better,
        lesson,
        glossary_terms
    ) = create_explanation(
        moment
    )

    classification = moment[
        "classification"
    ]

    css_class = classification_css_class(
        classification
    )

    best_move_text = (
        moment["best_san"]
        if moment["best_san"]
        else "Unavailable"
    )

    best_line_text = (
        moment["best_line"]
        if moment["best_line"]
        else "No continuation was returned."
    )

    # --------------------------------------------------------
    # HTML
    # --------------------------------------------------------

    moment_html = f"""
    <section class="coaching-moment">

        <div class="moment-heading">

            <div>
                <div class="eyebrow">
                    Coaching moment {moment_number}
                </div>

                <h2>
                    {html.escape(moment["move_label"])}
                    {html.escape(moment["played_san"])}
                </h2>
            </div>

            <div class="badge {css_class}">
                {html.escape(classification)}
            </div>

        </div>


        <div class="evaluation-strip">

            <div class="metric">
                <span>Before</span>

                <strong>
                    {html.escape(
                        format_eval(
                            moment["before_eval"]
                        )
                    )}
                </strong>
            </div>


            <div class="metric">
                <span>After</span>

                <strong>
                    {html.escape(
                        format_eval(
                            moment["after_eval"]
                        )
                    )}
                </strong>
            </div>


            <div class="metric">
                <span>Evaluation loss</span>

                <strong>
                    {moment["loss"]:.2f} pawns
                </strong>
            </div>


            <div class="metric">
                <span>Better move</span>

                <strong>
                    {html.escape(best_move_text)}
                </strong>
            </div>

        </div>


        <div class="boards">

            <article class="board-card">

                <h3>
                    1. Position before the move
                </h3>

                <p>
                    Study the position before revealing either
                    idea. What would you play here?
                </p>

                <div class="board">
                    {position_svg}
                </div>

            </article>


            <article class="board-card played">

                <h3>
                    2. Your move
                </h3>

                <p>
                    Red arrow:
                    <strong>
                        {html.escape(moment["played_san"])}
                    </strong>
                </p>

                <div class="board">
                    {played_svg}
                </div>

            </article>


            <article class="board-card best">

                <h3>
                    3. Stockfish suggestion
                </h3>

                <p>
                    Green arrow:
                    <strong>
                        {html.escape(best_move_text)}
                    </strong>
                </p>

                <div class="board">
                    {best_svg}
                </div>

            </article>

        </div>


        <div class="coaching-grid">

            <article class="explanation problem">

                <h3>
                    Why the played move was harmful
                </h3>

                <p>
                    {html.escape(why_bad)}
                </p>

            </article>


            <article class="explanation improvement">

                <h3>
                    Why the alternative is better
                </h3>

                <p>
                    {html.escape(why_better)}
                </p>

            </article>

        </div>


        <div class="variation">

            <span>
                Stockfish principal variation
            </span>

            <code>
                {html.escape(best_line_text)}
            </code>

        </div>


        <div class="lesson">

            <strong>
                Lesson to remember:
            </strong>

            {html.escape(lesson)}

        </div>

    </section>
    """

    return (
        moment_html,
        glossary_terms
    )


# ============================================================
# DYNAMIC GLOSSARY
# ============================================================

def create_glossary_html(
    used_terms
):

    preferred_order = [
        "Stockfish",
        "evaluation",
        "evaluation loss",
        "inaccuracy",
        "mistake",
        "blunder",
        "principal variation",
        "forcing move",
        "capture",
        "check",
        "material"
    ]

    glossary_entries = []

    for term in preferred_order:

        if term not in used_terms:
            continue

        definition = (
            GLOSSARY_DEFINITIONS.get(
                term
            )
        )

        if not definition:
            continue

        glossary_entries.append(
            f"""
            <div class="glossary-entry">

                <dt>
                    {html.escape(term.title())}
                </dt>

                <dd>
                    {html.escape(definition)}
                </dd>

            </div>
            """
        )

    if not glossary_entries:
        return ""

    return f"""
    <section class="glossary">

        <div class="eyebrow">
            Reference
        </div>

        <h2>
            Chess Terms Used in This Report
        </h2>

        <p class="glossary-introduction">
            Only terms used in the coaching report are included
            here. Move classifications and thresholds are specific
            to this feedback-bot project.
        </p>

        <dl class="glossary-list">

            {''.join(glossary_entries)}

        </dl>

    </section>
    """


# ============================================================
# BUILD COMPLETE HTML REPORT
# ============================================================

def build_report(
    game_data,
    moments,
    player_color
):

    white = game_data.get(
        "white",
        {}
    )

    black = game_data.get(
        "black",
        {}
    )

    player_name = get_player_name(
        game_data,
        player_color
    )

    opponent_name = get_opponent_name(
        game_data,
        player_color
    )

    orientation_text = (
        "White"
        if player_color == chess.WHITE
        else "Black"
    )

    game_url = game_data.get(
        "url",
        ""
    )

    # --------------------------------------------------------
    # COACHING MOMENTS + USED GLOSSARY TERMS
    # --------------------------------------------------------

    moment_sections = ""

    used_glossary_terms = set()

    for index, moment in enumerate(
        moments,
        start=1
    ):

        (
            moment_html,
            moment_terms
        ) = create_moment_html(
            moment,
            player_color,
            index
        )

        moment_sections += (
            moment_html
        )

        used_glossary_terms.update(
            moment_terms
        )

    if not moments:

        moment_sections = """
        <section class="empty-state">

            <h2>
                No major coaching moments detected
            </h2>

            <p>
                None of the selected player's moves crossed the
                current inaccuracy threshold.
            </p>

        </section>
        """

    glossary_html = create_glossary_html(
        used_glossary_terms
    )

    # --------------------------------------------------------
    # GAME LINK
    # --------------------------------------------------------

    game_link_html = ""

    if game_url:

        game_link_html = (
            f'<a class="game-link" '
            f'href="{html.escape(game_url)}">'
            f'Open original game'
            f'</a>'
        )

    # --------------------------------------------------------
    # FULL REPORT
    # --------------------------------------------------------

    report = f"""
<!DOCTYPE html>

<html lang="en">

<head>

    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>
        Chess Feedback Report
    </title>


    <style>

        :root {{
            color-scheme: light;

            --page: #eef2f6;
            --card: #ffffff;

            --text: #17212b;
            --muted: #647180;

            --line: #d8e0e8;

            --blue: #255ea8;

            --red: #b42318;
            --red-soft: #fff0ee;

            --green: #157347;
            --green-soft: #edf9f2;

            --orange: #b54708;
            --orange-soft: #fff4e5;

            --shadow:
                0 8px 25px rgba(24, 39, 58, 0.09);
        }}


        * {{
            box-sizing: border-box;
        }}


        body {{
            margin: 0;

            background: var(--page);

            color: var(--text);

            font-family:
                "Segoe UI",
                Arial,
                sans-serif;

            line-height: 1.55;
        }}


        .page {{
            width:
                min(
                    1500px,
                    calc(100% - 32px)
                );

            margin:
                30px auto 60px;
        }}


        /* ==================================================
           HERO
           ================================================== */

        .hero {{
            padding: 34px;

            border-radius: 20px;

            color: white;

            background:
                linear-gradient(
                    135deg,
                    #142c4c,
                    #235d8c
                );

            box-shadow:
                var(--shadow);
        }}


        .hero h1 {{
            margin:
                6px 0 12px;

            font-size:
                clamp(
                    30px,
                    5vw,
                    52px
                );

            line-height: 1.05;
        }}


        .hero p {{
            max-width: 800px;

            margin: 0;

            color: #dce9f5;

            font-size: 17px;
        }}


        .eyebrow {{
            color: #7fb6e3;

            font-size: 13px;

            font-weight: 800;

            letter-spacing: 0.12em;

            text-transform: uppercase;
        }}


        .game-summary {{
            display: grid;

            grid-template-columns:
                repeat(
                    4,
                    minmax(0, 1fr)
                );

            gap: 12px;

            margin-top: 24px;
        }}


        .summary-item {{
            padding: 15px;

            border:
                1px solid
                rgba(
                    255,
                    255,
                    255,
                    0.19
                );

            border-radius: 12px;

            background:
                rgba(
                    255,
                    255,
                    255,
                    0.09
                );
        }}


        .summary-item span {{
            display: block;

            color: #bcd4e8;

            font-size: 12px;

            text-transform: uppercase;
        }}


        .summary-item strong {{
            font-size: 17px;
        }}


        .game-link {{
            display: inline-block;

            margin-top: 22px;

            color: white;

            font-weight: 700;
        }}


        /* ==================================================
           COACHING MOMENT
           ================================================== */

        .coaching-moment {{
            margin-top: 27px;

            padding: 27px;

            border-radius: 18px;

            background: var(--card);

            box-shadow: var(--shadow);
        }}


        .moment-heading {{
            display: flex;

            align-items: flex-start;

            justify-content:
                space-between;

            gap: 20px;

            margin-bottom: 20px;
        }}


        .moment-heading h2 {{
            margin: 3px 0 0;

            font-size: 30px;
        }}


        .badge {{
            padding:
                8px 12px;

            border-radius:
                999px;

            font-size:
                13px;

            font-weight:
                800;

            letter-spacing:
                0.05em;
        }}


        .badge.inaccuracy {{
            color: var(--orange);

            background:
                var(--orange-soft);
        }}


        .badge.mistake,
        .badge.blunder {{
            color: var(--red);

            background:
                var(--red-soft);
        }}


        /* ==================================================
           EVALUATION
           ================================================== */

        .evaluation-strip {{
            display: grid;

            grid-template-columns:
                repeat(
                    4,
                    minmax(0, 1fr)
                );

            gap: 10px;

            margin-bottom: 23px;
        }}


        .metric {{
            padding: 13px;

            border:
                1px solid var(--line);

            border-radius: 12px;

            background: #f8fafc;
        }}


        .metric span {{
            display: block;

            color: var(--muted);

            font-size: 12px;

            text-transform:
                uppercase;
        }}


        .metric strong {{
            display: block;

            margin-top: 2px;

            font-size: 18px;
        }}


        /* ==================================================
           BOARDS
           ================================================== */

        .boards {{
            display: grid;

            grid-template-columns:
                repeat(
                    3,
                    minmax(0, 1fr)
                );

            gap: 18px;
        }}


        .board-card {{
            overflow: hidden;

            padding: 17px;

            border:
                1px solid var(--line);

            border-radius: 15px;

            background: #fafcfe;
        }}


        .board-card.played {{
            border-top:
                5px solid var(--red);
        }}


        .board-card.best {{
            border-top:
                5px solid var(--green);
        }}


        .board-card h3 {{
            margin: 0 0 3px;
        }}


        .board-card p {{
            min-height: 48px;

            margin:
                0 0 12px;

            color:
                var(--muted);
        }}


        .board {{
            width: 100%;
        }}


        .board svg {{
            display: block;

            width: 100%;

            height: auto;
        }}


        /* ==================================================
           EXPLANATIONS
           ================================================== */

        .coaching-grid {{
            display: grid;

            grid-template-columns:
                repeat(
                    2,
                    minmax(0, 1fr)
                );

            gap: 16px;

            margin-top: 20px;
        }}


        .explanation {{
            padding: 19px;

            border-radius: 14px;
        }}


        .explanation h3 {{
            margin: 0 0 8px;
        }}


        .explanation p {{
            margin: 0;
        }}


        .explanation.problem {{
            border:
                1px solid #f1c7c2;

            background:
                var(--red-soft);
        }}


        .explanation.improvement {{
            border:
                1px solid #b9dfc9;

            background:
                var(--green-soft);
        }}


        /* ==================================================
           PRINCIPAL VARIATION
           ================================================== */

        .variation {{
            margin-top: 18px;

            padding: 18px;

            border:
                1px solid var(--line);

            border-radius: 13px;

            background: #101923;

            color: white;
        }}


        .variation span {{
            display: block;

            margin-bottom: 8px;

            color: #9dc2e0;

            font-size: 12px;

            font-weight: 800;

            text-transform:
                uppercase;
        }}


        .variation code {{
            white-space: normal;

            color: white;

            font-size: 16px;
        }}


        /* ==================================================
           LESSON
           ================================================== */

        .lesson {{
            margin-top: 16px;

            padding:
                15px 17px;

            border-left:
                5px solid var(--blue);

            border-radius: 8px;

            background: #edf5fd;
        }}


        /* ==================================================
           GLOSSARY
           ================================================== */

        .glossary {{
            margin-top: 27px;

            padding: 27px;

            border-radius: 18px;

            background:
                var(--card);

            box-shadow:
                var(--shadow);
        }}


        .glossary h2 {{
            margin:
                4px 0 8px;

            font-size: 29px;
        }}


        .glossary-introduction {{
            margin:
                0 0 20px;

            color:
                var(--muted);
        }}


        .glossary-list {{
            display: grid;

            grid-template-columns:
                repeat(
                    2,
                    minmax(0, 1fr)
                );

            gap: 12px;

            margin: 0;
        }}


        .glossary-entry {{
            padding: 16px;

            border:
                1px solid
                var(--line);

            border-radius: 12px;

            background: #f8fafc;
        }}


        .glossary-entry dt {{
            margin-bottom: 5px;

            color: var(--blue);

            font-size: 17px;

            font-weight: 800;
        }}


        .glossary-entry dd {{
            margin: 0;

            color: var(--text);
        }}


        /* ==================================================
           EMPTY STATE
           ================================================== */

        .empty-state {{
            margin-top: 26px;

            padding: 30px;

            border-radius: 18px;

            background: white;

            box-shadow:
                var(--shadow);
        }}


        /* ==================================================
           FOOTER
           ================================================== */

        .footer {{
            margin-top: 25px;

            color: var(--muted);

            text-align: center;

            font-size: 13px;
        }}


        /* ==================================================
           RESPONSIVE
           ================================================== */

        @media (max-width: 1050px) {{

            .boards {{
                grid-template-columns:
                    1fr;
            }}


            .evaluation-strip {{
                grid-template-columns:
                    repeat(
                        2,
                        minmax(0, 1fr)
                    );
            }}

        }}


        @media (max-width: 700px) {{

            .page {{
                width:
                    min(
                        100% - 18px,
                        1500px
                    );

                margin-top: 10px;
            }}


            .hero,
            .coaching-moment,
            .glossary {{
                padding: 19px;

                border-radius: 13px;
            }}


            .game-summary,
            .evaluation-strip,
            .coaching-grid,
            .glossary-list {{
                grid-template-columns:
                    1fr;
            }}


            .moment-heading {{
                flex-direction:
                    column;
            }}

        }}

    </style>

</head>


<body>

    <main class="page">


        <header class="hero">

            <div class="eyebrow">
                Phase 4.2 visual coaching report
            </div>


            <h1>
                Chess Feedback Report
            </h1>


            <p>
                This report focuses on the largest evaluation
                losses made by {html.escape(player_name)} and
                compares the played move with Stockfish's
                recommended continuation.
            </p>


            <div class="game-summary">


                <div class="summary-item">

                    <span>
                        White
                    </span>

                    <strong>
                        {
                            html.escape(
                                str(
                                    white.get(
                                        "username",
                                        "Unknown"
                                    )
                                )
                            )
                        }
                        (
                        {
                            html.escape(
                                str(
                                    white.get(
                                        "rating",
                                        "?"
                                    )
                                )
                            )
                        }
                        )
                    </strong>

                </div>


                <div class="summary-item">

                    <span>
                        Black
                    </span>

                    <strong>
                        {
                            html.escape(
                                str(
                                    black.get(
                                        "username",
                                        "Unknown"
                                    )
                                )
                            )
                        }
                        (
                        {
                            html.escape(
                                str(
                                    black.get(
                                        "rating",
                                        "?"
                                    )
                                )
                            )
                        }
                        )
                    </strong>

                </div>


                <div class="summary-item">

                    <span>
                        Reviewing
                    </span>

                    <strong>
                        {html.escape(player_name)}
                    </strong>

                </div>


                <div class="summary-item">

                    <span>
                        Board orientation
                    </span>

                    <strong>
                        {orientation_text}
                    </strong>

                </div>


            </div>


            {game_link_html}


        </header>


        {moment_sections}


        {glossary_html}


        <footer class="footer">

            Move classifications and thresholds in this report
            are custom to this project and are not Chess.com
            classifications.

            <br>

            Material values are simplified teaching values.
            Stockfish evaluation is used separately to assess
            position strength.

        </footer>


    </main>


</body>

</html>
    """

    return report


# ============================================================
# SAVE REPORT
# ============================================================

def save_report(
    report_html
):

    output_path = Path(
        REPORT_FILENAME
    ).resolve()

    output_path.write_text(
        report_html,
        encoding="utf-8"
    )

    return output_path


# ============================================================
# MAIN PROGRAM
# ============================================================

def main():

    print()

    print("=" * 72)

    print(
        "CHESS FEEDBACK BOT - PHASE 4.2"
    )

    print("=" * 72)

    print()

    # --------------------------------------------------------
    # CHECK USERNAME
    # --------------------------------------------------------

    if (
        USERNAME
        == "YOUR_CHESS_COM_USERNAME"
    ):

        print(
            "Update USERNAME near the top "
            "of the script first."
        )

        return

    # --------------------------------------------------------
    # CHECK STOCKFISH PATH
    # --------------------------------------------------------

    if not os.path.isfile(
        STOCKFISH_PATH
    ):

        print(
            "Stockfish was not found at:"
        )

        print(
            STOCKFISH_PATH
        )

        return

    # --------------------------------------------------------
    # RETRIEVE GAME
    # --------------------------------------------------------

    try:

        print(
            "Retrieving latest completed game..."
        )

        game_data = (
            get_latest_completed_game(
                USERNAME
            )
        )

        game = parse_pgn(
            game_data["pgn"]
        )

        player_color = (
            determine_player_color(
                game_data
            )
        )

    except (
        requests.exceptions.RequestException
    ) as error:

        print()

        print(
            "Chess.com request failed:"
        )

        print(
            error
        )

        return

    except Exception as error:

        print()

        print(
            "Game retrieval or PGN parsing failed:"
        )

        print(
            error
        )

        return

    print(
        "Game and PGN retrieved successfully."
    )

    # --------------------------------------------------------
    # START STOCKFISH
    # --------------------------------------------------------

    engine = None

    try:

        print(
            "Starting Stockfish..."
        )

        engine = (
            chess.engine
            .SimpleEngine
            .popen_uci(
                STOCKFISH_PATH
            )
        )

        print(
            "Stockfish started."
        )

        print()

        print(
            "Analyzing game..."
        )

        print(
            "This can take a little while because "
            "Stockfish analyzes each position."
        )

        print()

        moments = analyze_game(
            game,
            engine,
            player_color
        )

    except Exception as error:

        print()

        print(
            "Stockfish analysis failed:"
        )

        print(
            error
        )

        return

    finally:

        if engine is not None:

            print()

            print(
                "Closing Stockfish..."
            )

            engine.quit()

    # --------------------------------------------------------
    # BUILD REPORT
    # --------------------------------------------------------

    try:

        print()

        print(
            "Building Phase 4.2 coaching report..."
        )

        report_html = build_report(
            game_data,
            moments,
            player_color
        )

        report_path = save_report(
            report_html
        )

    except Exception as error:

        print()

        print(
            "Report generation failed:"
        )

        print(
            error
        )

        return

    # --------------------------------------------------------
    # COMPLETE
    # --------------------------------------------------------

    print()

    print("=" * 72)

    print(
        "PHASE 4.2 COMPLETE"
    )

    print("=" * 72)

    print()

    print(
        "Report saved to:"
    )

    print(
        report_path
    )

    print()

    print(
        f"Coaching moments included: "
        f"{len(moments)}"
    )

    print()

    print(
        "Opening report in browser..."
    )

    webbrowser.open(
        report_path.as_uri()
    )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    main()