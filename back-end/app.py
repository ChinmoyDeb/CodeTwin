from flask import Flask, jsonify, json, flash, redirect, request, abort
from datetime import datetime
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_jwt_extended import create_access_token
from werkzeug.utils import secure_filename
import os
import json
import pandas as pd
import ntpath
import pdfkit as kit
import Preprocessing
import ResultProcessing
import SimilarityDetection
import SourceCodeFile
import difflib
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)

app.config['JWT_SECRET_KEY'] = 'secret'

# Files Upload
# Use a project-relative uploads folder so this runs on any machine
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
PDF_FOLDER = os.path.join(BASE_DIR, 'pdfFiles')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PDF_FOLDER, exist_ok=True)
app.secret_key = "secret key"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

bcrypt = Bcrypt(app)
jwt = JWTManager(app)
CORS(app)

# In-memory stores to replace MongoDB for a lightweight setup
# NOTE: This is ephemeral (process memory). For production, re-add a DB.
users_store = {}  # email -> user dict
_next_user_id = 1
results_store = []
ALLOWED_EXTENSIONS = {'txt', 'java'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def syntactic_similarity(code1: str, code2: str, debug: bool = False) -> float:
    """Returns syntactic similarity (0-100) between two code strings.

    We perform line-based matching but first filter out:
      - lines starting with '#include'
      - lines starting with '/*' or '//'
      - empty or whitespace-only lines

    The remaining lines are compared with SequenceMatcher(..., autojunk=False).
    If debug is True, prints excluded lines counts for quick inspection.
    """
    def clean_lines(text: str):
        """Balanced cleaning: remove includes, comment lines, and blank lines.

        Returns a list of stripped lines (keeps braces, short lines, and punctuation).
        """
        out = []
        for ln in text.splitlines():
            stripped = ln.strip()
            if not stripped:
                continue
            if stripped.startswith(('#include', '/*', '//')):
                continue
            out.append(stripped)
        return out

    a_lines = clean_lines(code1)
    b_lines = clean_lines(code2)

    if debug:
        print(f"[syntactic_similarity] a_lines={len(a_lines)}")
        print(f"[syntactic_similarity] b_lines={len(b_lines)}")

    # Fallback: if no lines remain after filtering, compare full original lines
    if not a_lines or not b_lines:
        a_lines = code1.splitlines()
        b_lines = code2.splitlines()

    matcher = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    return matcher.ratio() * 100.0


def _remove_comments(text: str) -> str:
    """Remove C-style // and /* */ comments."""
    pattern = r"//.*?$|/\*.*?\*/"
    return re.sub(pattern, '', text, flags=re.DOTALL | re.MULTILINE)


def _tokens_and_spans(text: str):
    """Return token list and character spans for each token in text.

    Tokens follow the user's spec: identifiers and a small set of symbols.
    Identifiers that are not language keywords are normalized to 'ID'.
    """
    keywords = {
        'auto','break','case','char','const','continue','default','do','double','else','enum','extern',
        'float','for','goto','if','int','long','register','return','short','signed','sizeof','static',
        'struct','switch','typedef','union','unsigned','void','volatile','while',
        'printf','scanf','main'
    }
    tokens = []
    spans = []
    for m in re.finditer(r"[A-Za-z_]\w*|[{}();=+\-*/<>]", text):
        tok = m.group(0)
        if re.match(r"^[A-Za-z_]\w*$", tok):
            if tok in keywords:
                tokens.append(tok)
            else:
                tokens.append('ID')
        else:
            tokens.append(tok)
        spans.append((m.start(), m.end()))
    return tokens, spans


def token_based_shared_snippets(texts, min_tokens=3):
    """Return matching token-blocks between two texts and the comment-stripped texts.

    - texts: list of two raw strings [a, b]
    - min_tokens: minimum number of matching tokens to consider a block

    Returns: (shared_snippets, files_texts, syntactic_score)
    shared_snippets: list of {id, a_start, a_end, b_start, b_end, size}
    files_texts: the comment-stripped texts used for highlighting
    syntactic_score: ratio*100 from SequenceMatcher on normalized token lists
    """
    shared = []
    if len(texts) < 2:
        return shared, texts, 0.0
    a_raw = texts[0]
    b_raw = texts[1]
    a = _remove_comments(a_raw)
    b = _remove_comments(b_raw)

    a_toks, a_spans = _tokens_and_spans(a)
    b_toks, b_spans = _tokens_and_spans(b)

    # Fallback: if tokenization yields nothing, fall back to raw SequenceMatcher
    if not a_toks or not b_toks:
        s = difflib.SequenceMatcher(None, a, b, autojunk=False)
        blocks = s.get_matching_blocks()
        idx = 0
        for blk in blocks:
            if blk.size and blk.size >= 20:
                shared.append({
                    'id': idx,
                    'a_start': blk.a,
                    'a_end': blk.a + blk.size,
                    'b_start': blk.b,
                    'b_end': blk.b + blk.size,
                    'size': blk.size
                })
                idx += 1
        return shared, [a, b], s.ratio() * 100.0

    matcher = difflib.SequenceMatcher(None, a_toks, b_toks, autojunk=False)
    blocks = matcher.get_matching_blocks()
    idx = 0
    for blk in blocks:
        # blk.size is number of tokens matched
        if blk.size and blk.size >= min_tokens:
            a_tok_start = blk.a
            a_tok_end = blk.a + blk.size - 1
            b_tok_start = blk.b
            b_tok_end = blk.b + blk.size - 1

            # Map token indices to character spans in the comment-stripped texts
            a_start = a_spans[a_tok_start][0]
            a_end = a_spans[a_tok_end][1]
            b_start = b_spans[b_tok_start][0]
            b_end = b_spans[b_tok_end][1]

            shared.append({
                'id': idx,
                'a_start': a_start,
                'a_end': a_end,
                'b_start': b_start,
                'b_end': b_end,
                'size': blk.size
            })
            idx += 1

    return shared, [a, b], matcher.ratio() * 100.0


# Upload Mechanism
@app.route('/upload', methods=['POST'])
def upload_file():
    result = ""
    print("start")
    # if request.method == 'POST':
    print(len(request.files))
    print(request.files)
    print(request.files.getlist('file'))
    if len(request.files) == 0:
        print("flash")
        flash('No file part')

    files = request.files.getlist('file')
    for file in files:
        filename = secure_filename(file.filename)
        print(filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        result = jsonify('Files Successfully Uploaded')
    return result


# Registration Mechanism
@app.route('/users/registration', methods=['POST'])
def register():
    global _next_user_id
    data = request.get_json() or {}
    first_name = data.get('first_name')
    last_name = data.get('last_name')
    email = data.get('email')
    raw_password = data.get('password')

    if not email or not raw_password:
        return abort(400)

    if email in users_store:
        return jsonify({'result': 'email already registered'}), 400

    hashed = bcrypt.generate_password_hash(raw_password)
    created = datetime.utcnow()

    user = {
        '_id': _next_user_id,
        'first_name': first_name,
        'last_name': last_name,
        'email': email,
        'password': hashed,
        'created': created
    }

    users_store[email] = user
    _next_user_id += 1

    result = {'email': email + ' registered'}
    return jsonify({'result': result})


# Login Mechanism
@app.route('/users/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return abort(400)

    user = users_store.get(email)
    if not user:
        return abort(401)

    if bcrypt.check_password_hash(user['password'], password):
        access_token = create_access_token(identity={
            'first_name': user.get('first_name'),
            'last_name': user.get('last_name'),
            'email': user.get('email')
        })
        return jsonify({'token': access_token})
    else:
        return abort(404)


# Plagiarism Detection Process
@app.route('/process')
def getSourceCodeFiles():
    # Use only the two most recently uploaded files so repeated comparisons
    # don't keep showing the very first uploaded files.
    directoryListing = os.listdir(UPLOAD_FOLDER)
    # build full paths
    full_paths = [os.path.join(UPLOAD_FOLDER, item) for item in directoryListing]
    # sort by modification time (oldest -> newest)
    full_paths.sort(key=lambda p: os.path.getmtime(p))
    # pick the last two (or fewer if not available)
    if len(full_paths) >= 2:
        filesAdd = full_paths[-2:]
    else:
        filesAdd = full_paths
    print(filesAdd)
    src = SourceCodeFile.SourceCodeFile()
    new_doc_file = src.read_files(filesAdd)
    pre_process = Preprocessing.PreProcessing()
    processed_files = pre_process.preProcessing(new_doc_file)
    tfidfFile = pre_process.tFIDFTransformation(processed_files)
    # tfidfResProcess = ResultProcessing.ResultProcessing().tfidfResults(tfidfFile)
    tfidfResProcess = Preprocessing.PreProcessing().tfidfResults(processed_files)
    svdFile = pre_process.singularValueDecomposition(tfidfFile)
    simDetect = SimilarityDetection.SimilarityDetection().detectSimilarity(svdFile)
    resProcess = ResultProcessing.ResultProcessing().results(simDetect)
    # print(len(tfidfResProcess))
    # print(len(resProcess))
    # print(tfidfResProcess.keys())
    # print(tfidfResProcess["address"])
    dataList = dict()
    # new_dict = dict([(value, key) for key, value in tfidfResProcess.items()])

    tfidProcFiles = dict()
    for (key, value) in tfidfResProcess.items():
        for count in range(0, len(value)):
            if count not in tfidProcFiles:
                tfidProcFiles[count] = dict()
            tempDict = tfidProcFiles[count]
            tempDict[key] = value[count]
            tfidProcFiles[count] = tempDict
    # print(tfidProcFiles)

    for x in range(0, len(resProcess)):
        process = resProcess[x]
        filePath = filesAdd[x]
        # tfid = tfidfResProcess[x]
        # print(tfid)

        processes = dict()
        for y in range(0, len(process)):
            processes[y] = process[y]

        dataDict = dict()
        dataDict["file"] = filePath
        dataDict["info"] = processes
        dataList[x] = dataDict

    print("data list " + str(dataList))

    # Use token-based matching (identifier-normalized) to compute matching
    # blocks and the syntactic percentage. This favors matching blocks like
    # full functions even when identifiers differ. Comments are removed for
    # tokenization and highlight mapping.
    try:
        # min_tokens controls minimal token block size to include as a match
        shared_snippets, files_texts, _syntactic_from_tokens = token_based_shared_snippets(new_doc_file, min_tokens=3)
    except Exception:
        shared_snippets = []
        files_texts = new_doc_file

    # Compute syntactic and semantic similarity on RAW file texts (no preprocessing)
    syntactic_pct = None
    semantic_pct = None
    final_pct = None
    try:
        if len(new_doc_file) >= 2:
            raw_a = new_doc_file[0]
            raw_b = new_doc_file[1]
            # Prefer token-based syntactic comparison (identifier-normalized).
            try:
                shared_snippets, files_texts_from_tokens, syntactic_score = token_based_shared_snippets([raw_a, raw_b], min_tokens=3)
                # Use token-based sanitized texts for highlighting
                files_texts = files_texts_from_tokens
                # If token routine found matches, use that score
                syntactic_pct = round(syntactic_score, 2)
                # ensure shared_snippets comes from the token-based routine
                # (we may have already set shared_snippets above; overwrite to be sure)
            except Exception:
                # Fallback to simple line-based comparison if token flow fails
                a_lines = raw_a.splitlines()
                b_lines = raw_b.splitlines()
                syntactic = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False).ratio() * 100.0
                syntactic_pct = round(syntactic, 2)
            # TF-IDF semantic similarity with exact settings
            try:
                # EXACT TF-IDF settings required by baseline: do not alter texts
                vect = TfidfVectorizer(ngram_range=(1, 1), stop_words=None, lowercase=False, use_idf=True)
                tfidf = vect.fit_transform([raw_a, raw_b])
                sem = float(cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0]) * 100.0
                semantic_pct = round(sem, 2)
            except Exception:
                semantic_pct = round(0.0, 2)

            final_pct = round(0.4 * (syntactic_pct or 0.0) + 0.6 * (semantic_pct or 0.0), 2)
    except Exception:
        syntactic_pct = None
        semantic_pct = None
        final_pct = None

    return jsonify(info=dataList, tfidResult=tfidProcFiles, files_texts=files_texts, shared_snippets=shared_snippets,
                   syntactic=syntactic_pct, semantic=semantic_pct, final=final_pct)


@app.route('/saveResults', methods=["POST"])
def saveResults():
    data = request.get_json() or {}
    entry = {
        'timestamp': datetime.utcnow().isoformat(),
        'data': data
    }
    results_store.append(entry)
    return jsonify({'result': 'saved', 'id': len(results_store)-1})


@app.route('/clear_uploads', methods=['POST'])
def clear_uploads():
    """Delete all files in the uploads directory. Returns number deleted."""
    deleted = 0
    try:
        for fname in os.listdir(UPLOAD_FOLDER):
            fpath = os.path.join(UPLOAD_FOLDER, fname)
            if os.path.isfile(fpath):
                os.remove(fpath)
                deleted += 1
    except Exception as e:
        return jsonify({'result': 'error', 'message': str(e)}), 500
    return jsonify({'result': 'cleared', 'deleted': deleted})


@app.route('/results', methods=["GET"])
def getResults():
    return jsonify(results_store)


if __name__ == '__main__':
    app.run()
