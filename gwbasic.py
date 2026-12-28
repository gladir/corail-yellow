#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@name: gwbasic.py
@author: Sylvain Maltais (support@gladir.com)
@created: 2026
@website(https://www.gladir.com/corail-yellow)
@abstract(Target: Python 3)

Interpréteur GW-BASIC, clone de la commande GWBASIC.PAS du projet Corail.
Aucune dépendance : uniquement la bibliothèque standard de Python 3.

Les textes du BASIC sont des chaînes où chaque caractère vaut un octet
(encodage « latin-1 »), comme sous DOS.
"""

import atexit
import math
import os
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import time

try:
    import termios
except ImportError:  # Windows
    termios = None
try:
    import msvcrt
except ImportError:  # Unix
    msvcrt = None

VERSION = '0.83'
MAX_LINE = 2000
MAX_FILE = 15
MAX_DIM = 8
MAX_FOR = 32
MAX_GOSUB = 100
MAX_WHILE = 32
MAX_PARM = 8
MAX_NUM = 1.701411834604692E+38


def octets(s):
    """Texte Python vers le texte du BASIC : un caractère par octet UTF-8."""
    return s.encode('utf-8').decode('latin-1')


# Table des mots réservés : les index 1 à 116 correspondent aux jetons $81 à
# $F4 du GW-BASIC, 128 à 164 aux jetons $FF81 à $FFA5, 165 à 204 aux jetons
# $FE81 à $FEA8 et 205 à 215 aux jetons $FD81 à $FD8B. « _ » = emplacement vide.
KW = {k: w for k, w in enumerate("""
END FOR NEXT DATA INPUT DIM READ LET GOTO RUN IF RESTORE GOSUB RETURN REM STOP
PRINT CLEAR LIST NEW ON WAIT DEF POKE CONT _ _ OUT LPRINT LLIST _ WIDTH ELSE
TRON TROFF SWAP ERASE EDIT ERROR RESUME DELETE AUTO RENUM DEFSTR DEFINT DEFSNG
DEFDBL LINE WHILE WEND CALL _ _ _ WRITE OPTION RANDOMIZE OPEN CLOSE LOAD MERGE
SAVE COLOR CLS MOTOR BSAVE BLOAD SOUND BEEP PSET PRESET SCREEN KEY LOCATE _ TO
THEN TAB( STEP USR FN SPC( NOT ERL ERR STRING$ USING INSTR _ VARPTR CSRLIN
POINT OFF INKEY$ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ AND OR XOR EQV IMP MOD _ HELP
SLEEP CAT CLR LTRIM$ RTRIM$ TRIM$ _ _ _ _ LEFT$ RIGHT$ MID$ SGN INT ABS SQR
RND SIN LOG EXP COS TAN ATN FRE INP POS LEN STR$ VAL ASC CHR$ PEEK SPACE$ OCT$
HEX$ LPOS CINT CSNG CDBL FIX PEN STICK STRIG EOF LOC LOF FILES FIELD SYSTEM
NAME LSET RSET KILL PUT GET RESET COMMON CHAIN DATE$ TIME$ PAINT COM CIRCLE
DRAW PLAY TIMER ERDEV IOCTL CHDIR MKDIR RMDIR SHELL ENVIRON VIEW WINDOW PMAP
PALETTE LCOPY CALLS _ _ _ PCOPY _ LOCK UNLOCK CVI CVS CVD MKI$ MKS$ MKD$ _ _ _
_ EXTERR
""".split(), 1) if w != '_'}

# Messages d'erreur (numéros identiques à ceux du GW-BASIC)
ERRMSG = dict(enumerate((
    'NEXT sans FOR', 'Erreur de syntaxe', 'RETURN sans GOSUB', 'Plus de DATA',
    'Appel de fonction illégal', 'Dépassement de capacité', 'Mémoire insuffisante',
    'Numéro de ligne indéfini', 'Indice hors limites', 'Définition en double', 'Division par zéro',
    'Illégal en mode direct', 'Types incompatibles', "Plus d'espace pour les chaînes",
    'Chaîne trop longue', 'Formule de chaîne trop complexe', 'Impossible de continuer',
    'Fonction utilisateur non définie', 'Pas de RESUME', 'RESUME sans erreur', '',
    'Opérande manquant', 'Débordement du tampon de ligne', 'Délai du périphérique dépassé',
    'Défaillance du périphérique', 'FOR sans NEXT', 'Plus de papier', '', 'WHILE sans WEND',
    'WEND sans WHILE', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '',
    'Débordement de FIELD', 'Erreur interne', 'Mauvais numéro de fichier', 'Fichier introuvable',
    'Mauvais mode de fichier', 'Fichier déjà ouvert', '', "Erreur d'E/S du périphérique",
    'Le fichier existe déjà', '', '', 'Disque plein', 'Lecture au-delà de la fin',
    "Mauvais numéro d'enregistrement", 'Mauvais nom de fichier', '',
    'Instruction directe dans le fichier', 'Trop de fichiers', 'Périphérique non disponible',
    'Débordement du tampon de communication', 'Permission refusée', 'Disque pas prêt',
    'Erreur de support du disque', 'Fonction avancée', 'Renommage entre disques',
    "Erreur d'accès chemin/fichier", 'Chemin introuvable'), 1))

kEND, kFOR, kNEXT, kDATA, kINPUT, kDIM, kREAD, kLET, kGOTO, kRUN = range(1, 11)
kIF, kRESTORE, kGOSUB, kRETURN, kREM, kSTOP, kPRINT, kCLEAR = range(11, 19)
kLIST, kNEW, kON, kWAIT, kDEF, kPOKE, kCONT = range(19, 26)
kOUT, kLPRINT, kLLIST = 28, 29, 30
kWIDTH, kELSE, kTRON, kTROFF, kSWAP, kERASE, kEDIT, kERROR, kRESUME = range(32, 41)
kDELETE, kAUTO, kRENUM = 41, 42, 43
kDEFSTR, kDEFDBL, kLINE, kWHILE, kWEND, kCALL = 44, 47, 48, 49, 50, 51
kWRITE, kOPTION, kRANDOMIZE, kOPEN, kCLOSE, kLOAD, kMERGE, kSAVE = range(55, 63)
kCOLOR, kCLS, kMOTOR, kBSAVE, kBLOAD, kSOUND, kBEEP, kPSET = range(63, 71)
kPRESET, kSCREEN, kKEY, kLOCATE = 71, 72, 73, 74
kTO, kTHEN, kTAB, kSTEP, kUSR, kFN, kSPC, kNOT, kERL, kERR = range(76, 86)
kSTRING, kUSING, kINSTR = 86, 87, 88
kVARPTR, kCSRLIN, kPOINT, kOFF, kINKEY = 90, 91, 92, 93, 94
kAND, kOR, kXOR, kEQV, kIMP, kMOD = 110, 111, 112, 113, 114, 115
kHELP, kSLEEP, kCAT, kCLR, kLTRIM, kTRIM = 117, 118, 119, 120, 121, 123
kLEFT, kRIGHT, kMID, kRND, kFRE, kLEN, kVAL = 128, 129, 130, 135, 142, 145, 147
kHEX, kPEN, kSTRIG, kFILES, kFIELD, kSYSTEM, kNAME = 153, 159, 161, 165, 166, 167, 168
kLSET, kRSET, kKILL, kPUT, kGET, kRESET, kCOMMON, kCHAIN = range(169, 177)
kDATE, kTIME, kPAINT, kCOM, kCIRCLE, kDRAW, kPLAY, kTIMER = range(177, 185)
kERDEV, kIOCTL, kCHDIR, kMKDIR, kRMDIR, kSHELL, kENVIRON, kVIEW = range(185, 193)
kWINDOW, kPMAP, kPALETTE, kLCOPY, kCALLS = 193, 194, 195, 196, 197
kPCOPY, kLOCK, kUNLOCK, kCVI, kMKI, kEXTERR = 201, 203, 204, 205, 208, 215

MSG_BREAK = 'Interrompu'
MSG_AT_LINE = octets(' à la ligne ')

DIGITS = frozenset('0123456789')
ALPHA = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
NAME_CHARS = ALPHA | DIGITS | {'.'}
UPPER = str.maketrans('abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')


# ----- Fonctions générales ----------------------------------------------------

def upper(s):
    """Majuscules ASCII seulement : les autres octets sont conservés."""
    return s.translate(UPPER)


def lt(s):
    return s.lstrip(' \t')


def rt(s):
    return s.rstrip(' \t')


def rep(c, n):
    return c * max(0, min(255, int(n)))


def copy(s, start, length=255):
    start = max(start, 1)
    return s[start - 1:start - 1 + max(0, length)]


def span(s, p, chars):
    """Nombre de caractères consécutifs de « chars » à partir de p."""
    q = p
    while q < len(s) and s[q] in chars:
        q += 1
    return q - p


def round_i(x):
    """Arrondi à l'entier le plus proche, les moitiés s'éloignant de zéro."""
    if x != x:
        return 0
    if x > 9.0E18:
        return 9223372036854775807
    if x < -9.0E18:
        return -9223372036854775808
    return int(x + 0.5) if x >= 0 else -int(0.5 - x)


def sng(x):
    """Arrondit à la simple précision."""
    try:
        return struct.unpack('f', struct.pack('f', x))[0]
    except OverflowError:
        return math.copysign(MAX_NUM, x)


def word(x):
    return round_i(x) & 0xFFFF


def signed16(v):
    return v - 65536 if v > 32767 else v


def tdiv(a, b):
    """Division entière tronquée vers zéro."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def tmod(a, b):
    """Reste du signe du dividende."""
    r = abs(a) % abs(b)
    return -r if a < 0 else r


def compare(a, b):
    return (a > b) - (a < b)


def max_t(a, b):
    if a == '#' or b == '#':
        return '#'
    return '!' if a == '!' or b == '!' else '%'


def tok_str(k):
    return chr(0x80 + k) if k <= 126 else '\xff' + chr(k)


# ----- Conversion des textes --------------------------------------------------

def to_unicode(s):
    """Octets en UTF-8, sinon page de code 437 (programmes DOS)."""
    raw = s.encode('latin-1', 'replace')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp437')


def from_os(s):
    """Texte du système (nom de fichier, variable) vers le texte du BASIC."""
    return os.fsencode(s).decode('latin-1')


def to_path(s):
    """Texte du BASIC vers un nom de fichier du système."""
    raw = s.encode('latin-1', 'replace')
    try:
        return os.fsdecode(raw)
    except UnicodeDecodeError:  # Windows
        return raw.decode('cp437')


def read_file(path):
    try:
        with open(path, 'rb') as f:
            return f.read().decode('latin-1')
    except (OSError, ValueError):
        return None


def write_file(path, data, mode='wb'):
    try:
        with open(path, mode) as f:
            f.write(data.encode('latin-1', 'replace'))
        return True
    except (OSError, ValueError):
        return False


class GwError(Exception):
    """Erreur BASIC."""

    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


class GwExit(Exception):
    """Fin de l'entrée clavier : on quitte l'interpréteur."""


class Store:
    """Ensemble de valeurs adressables (variables simples ou tableau)."""

    def __init__(self):
        self.d = {}
        self.type = '!'   # Tableaux seulement
        self.dim = []     # Tableaux seulement
        self.count = 0    # Tableaux seulement


class Ref:
    """Référence à une variable ou à un élément de tableau."""

    __slots__ = ('s', 'k', 't')

    def __init__(self, s, k, t):
        self.s = s
        self.k = k
        self.t = t

    def get(self):
        v = self.s.d.get(self.k)
        if v is None:
            return '' if self.t == '$' else 0
        return v

    def set(self, v):
        self.s.d[self.k] = v

    def id(self):
        return (id(self.s), self.k)


class Input:
    """Lecture de l'entrée standard sans le tampon de Python."""

    def __init__(self):
        self.buf = b''
        try:
            self.fd = sys.stdin.fileno()
        except (AttributeError, OSError, ValueError):
            self.fd = -1

    def _fill(self):
        if self.fd < 0:
            return False
        try:
            data = os.read(self.fd, 4096)
        except OSError:
            return False
        self.buf += data
        return bool(data)

    def ready(self, timeout):
        if self.buf or self.fd < 0:
            return True
        if msvcrt is not None:
            if os.isatty(self.fd):
                if not msvcrt.kbhit():
                    time.sleep(timeout)
                return msvcrt.kbhit()
            return True
        try:
            return bool(select.select([self.fd], [], [], timeout)[0])
        except (OSError, ValueError):
            return True

    def read(self, n):
        if not self.buf:
            self._fill()
        data, self.buf = self.buf[:n], self.buf[n:]
        return data.decode('latin-1')

    def readline(self):
        """Retourne la ligne lue, ou None à la fin de l'entrée."""
        while b'\n' not in self.buf:
            if not self._fill():
                if not self.buf:
                    return None
                data, self.buf = self.buf, b''
                return data.decode('latin-1')
        line, self.buf = self.buf.split(b'\n', 1)
        return line.decode('latin-1')


class GwBasic:

    def __init__(self):
        # Programme : liste triée de [numéro, texte en jetons]
        self.prog = []
        self.currLine = self.directLine = self.editBuf = ''
        self.currPos = self.currLinePtr = self.stmtPtr = self.stmtPos = 0
        self.forceLine = -1
        self.errNum = self.errLin = self.onErrLine = 0
        self.inHandler = False
        self.resPtr = self.resPos = 0
        self.jumped = self.stopExec = self.terminated = self.tron = False
        self.keyFunction = self.breakFlag = False
        self.contOk = self.contJump = False
        self.contPtr = self.contPos = 0
        # Accumulateur : type (%, !, #, $), valeur numérique et chaîne
        self.vt = '!'
        self.vn = 0
        self.vs = ''
        self.vars = Store()
        self.arrays = {}
        self.fns = {}
        self.defT = {}
        self.optBase = self.fnDepth = self.evDepth = 0
        self.forStk = []
        self.gosubStk = []
        self.whileStk = []
        self.dataPtr = 1
        self.dataPos = self.dataLine = 0
        self.dataIn = False
        self.rndX = 0
        self.outF = self.lpCol = 0
        self.files = {}
        self.fields = []
        self.keyBuf = ''
        self.fileName = ''
        self.keyList = dict(enumerate(('LIST ', 'RUN\r', 'LOAD"', 'SAVE"', 'CONT\r', ',"LPT1',
                                       'TRON\r', 'TROFF\r', 'KEY ', 'SCREEN'), 1))
        self.autoLine = self.autoStep = 10
        self.isAuto = self.isEdit = False
        self.showOk = True
        self.defSeg = 0
        self.mem = {}
        self.pollCnt = 0
        self.pOct = self.pLen = 4
        self.pTempo = 120
        self.pStyle = 7
        self.evLine = {}
        self.evSt = {}
        self.evPend = {}
        self.timerInt = 1
        self.timerRef = 0
        self.commonStr = ','
        self.env = {}
        self.usrDef = 0
        self.varPtrs = {}
        self.ptrKeys = {}
        # Écran texte
        self.scrW = 80
        self.vTop = 1
        self.vBot = 24
        self.row = 1
        self.col = 0
        self.ttyIn = sys.stdin is not None and sys.stdin.isatty()
        self.ttyOut = sys.stdout.isatty()
        self.out = sys.stdout.buffer
        self.stdin = Input()
        self.raw = False
        self.ttySaved = None
        self.eofCount = 0
        # Écran graphique
        self.inGraph = False
        self.gMode = 0
        self.gw = 640
        self.gh = 200
        self.glx = self.gly = self.gCol = self.gRow = 0
        self.gFore = 15
        self.gBack = 0
        self.pix = {}
        self.gText = {}
        self.palette = []
        self.gDirty = False
        self.gLast = 0
        self.viewOn = self.winOn = self.winScr = False
        self.vx1 = self.vy1 = self.vx2 = self.vy2 = self.vox = self.voy = 0
        self.wx1 = self.wy1 = 0
        self.wx2 = self.wy2 = 1
        self.drawScale = 4
        self.statements = self.makeStatements()
        self.clearAll()

    # ----- Utilitaires -------------------------------------------------------

    def err(self, n):
        raise GwError(n)

    def synErr(self):
        raise GwError(2)

    def cint(self, x):
        if x <= -32768.5 or x >= 32767.5:
            self.err(6)
        return round_i(x)

    # ----- Analyse du texte de la ligne courante ------------------------------

    def cur(self):
        s, p = self.currLine, self.currPos
        return s[p] if p < len(s) else '\0'

    def nextCh(self):
        """Saute les espaces et retourne le caractère courant."""
        s = self.currLine
        p = self.currPos
        n = len(s)
        while p < n:
            c = s[p]
            if c != ' ' and c != '\t':
                self.currPos = p
                return c
            p += 1
        self.currPos = p
        return '\0'

    def tokAt(self, p):
        s = self.currLine
        if p >= len(s):
            return 0
        c = ord(s[p])
        if c == 0xFF:
            return ord(s[p + 1]) if p + 1 < len(s) else 0
        return c - 0x80 if c >= 0x81 else 0

    def peekTok(self):
        self.nextCh()
        return self.tokAt(self.currPos)

    def skipTok(self):
        self.currPos += 2 if self.cur() == '\xff' else 1

    def acceptTok(self, t):
        if self.nextCh() < '\x81' or self.tokAt(self.currPos) != t:
            return False
        self.skipTok()
        return True

    def expectTok(self, t):
        if not self.acceptTok(t):
            self.synErr()

    def accept(self, c):
        if self.nextCh() != c:
            return False
        self.currPos += 1
        return True

    def expect(self, c):
        if not self.accept(c):
            self.synErr()

    def isDigit(self):
        return self.nextCh() in DIGITS

    def endOfStmt(self):
        c = self.nextCh()
        return c == '\0' or c == ':' or c == "'" or self.tokAt(self.currPos) == kELSE

    def moreArg(self):
        """Vrai si un paramètre facultatif est présent."""
        return not self.endOfStmt() and self.nextCh() != ','

    def skipString(self):
        p = self.currLine.find('"', self.currPos + 1)
        self.currPos = (len(self.currLine) if p < 0 else p) + 1

    def skipLine(self):
        self.currPos = len(self.currLine)

    def skipData(self):
        """Avance jusqu'à la fin d'un DATA (':' hors guillemets)."""
        q = False
        while self.currPos < len(self.currLine):
            c = self.currLine[self.currPos]
            if c == '"':
                q = not q
            elif c == ':' and not q:
                return
            self.currPos += 1

    def skipStmt(self):
        """Avance jusqu'à la fin de l'instruction courante."""
        while self.currPos < len(self.currLine):
            c = self.currLine[self.currPos]
            if c == '"':
                self.skipString()
            elif c == ':' or c == "'" or self.tokAt(self.currPos) == kELSE:
                return
            else:
                self.currPos += 2 if c == '\xff' else 1

    def readName(self):
        """Lecture d'un nom de variable, avec son suffixe de type."""
        self.nextCh()
        s = self.currLine
        p = q = self.currPos
        n = len(s)
        while q < n and s[q] in NAME_CHARS:
            q += 1
        k = s[p:min(q, p + 40)]
        t = s[q] if q < n else '\0'
        if t in '%!#$':
            q += 1
        else:
            t = self.defT.get(k[:1], '!')
        self.currPos = q
        return k + t

    def parseLineNum(self):
        if not self.isDigit():
            self.synErr()
        n = 0
        c = self.cur()
        while c in DIGITS:
            if n < 100000:
                n = n * 10 + int(c)
            self.currPos += 1
            c = self.cur()
        if n > 65529:
            self.synErr()
        return n

    def readWord(self):
        k = ''
        self.nextCh()
        c = self.cur()
        while c in ALPHA:
            k += c
            self.currPos += 1
            c = self.cur()
        return k

    # ----- Liste des lignes du programme --------------------------------------

    def findLine(self, n):
        """Retourne (trouvée, position à partir de 1)."""
        lo, hi = 0, len(self.prog) - 1
        while lo <= hi:
            m = (lo + hi) >> 1
            num = self.prog[m][0]
            if num == n:
                return True, m + 1
            if num < n:
                lo = m + 1
            else:
                hi = m - 1
        return False, lo + 1

    def storeLine(self, n, text):
        found, i = self.findLine(n)
        if found:
            del self.prog[i - 1]
        if text == '':
            return
        if len(self.prog) >= MAX_LINE:
            self.err(7)
        self.prog.insert(i - 1, [n, text])

    def loadLine(self, p):
        if p == 0:
            self.currLine = self.directLine
        else:
            self.currLine = self.prog[p - 1][1] if p <= len(self.prog) else ''
        self.currLinePtr = p

    # ----- Conversion en jetons (comme le « cruncher » du GW-BASIC) ------------

    @staticmethod
    def matchKW(s, up, i):
        """Retourne (jeton, longueur) du mot réservé à la position i."""
        n = len(s)
        if i + 4 < n and up.startswith('GO ', i):
            j = i + 2
            while j + 1 < n and s[j] == ' ':
                j += 1
            if up.startswith('TO', j):
                return kGOTO, j + 2 - i
            if up.startswith('SUB', j):
                return kGOSUB, j + 3 - i
        for k, w in KW.items():
            if up.startswith(w, i):
                size = len(w)
                if (w[-1] == '(' or k == kFN or k == kUSR or i + size >= n or
                        up[i + size] not in NAME_CHARS):
                    return k, size
        return 0, 0

    def crunch(self, s):
        r = []
        up = upper(s)
        i = 0
        n = len(s)
        inQ = lit = dataM = False
        while i < n:
            c = s[i]
            u = up[i]
            if lit:
                r.append(c)
            elif c == '"':
                inQ = not inQ
                r.append(c)
            elif inQ:
                r.append(c)
            elif dataM:
                r.append(c)
                if c == ':':
                    dataM = False
            elif c == "'":
                lit = True
                r.append(c)
            elif c == '?':
                r.append(tok_str(kPRINT))
            elif u in ALPHA:
                k, size = self.matchKW(s, up, i)
                if k > 0:
                    r.append(tok_str(k))
                    i += size
                    if k == kREM:
                        lit = True
                    if k == kDATA:
                        dataM = True
                    continue
                while i < n and up[i] in NAME_CHARS:
                    r.append(up[i])
                    i += 1
                continue
            elif c in DIGITS or c == '.':
                while i < n and (s[i] in DIGITS or s[i] == '.'):
                    r.append(s[i])
                    i += 1
                if i + 1 < n and up[i] in 'ED' and s[i + 1] in '0123456789+-':
                    r.append(up[i] + s[i + 1])
                    i += 2
                    while i < n and s[i] in DIGITS:
                        r.append(s[i])
                        i += 1
                continue
            elif c == '&':
                r.append(c)
                i += 1
                while i < n and up[i] in '0123456789ABCDEFHO':
                    r.append(up[i])
                    i += 1
                continue
            elif c < '\x80':
                r.append(c)
            i += 1
        return ''.join(r)[:255]

    @staticmethod
    def detok(s):
        """Conversion inverse, pour LIST et SAVE."""
        r = []
        n = len(s)
        i = 0
        inQ = lit = dataM = False
        while i < n:
            c = s[i]
            if lit:
                r.append(c)
            elif c == '"':
                inQ = not inQ
                r.append(c)
            elif inQ:
                r.append(c)
            elif dataM:
                r.append(c)
                if c == ':':
                    dataM = False
            elif c == "'":
                lit = True
                r.append(c)
            elif c >= '\x81':
                if c == '\xff':
                    i += 1
                    t = ord(s[i]) if i < n else 0
                else:
                    t = ord(c) - 0x80
                r.append(KW.get(t, ''))
                if t == kREM:
                    lit = True
                if t == kDATA:
                    dataM = True
            else:
                r.append(c)
            i += 1
        return ''.join(r)

    # ----- Écran ---------------------------------------------------------------

    def emit(self, s):
        """Écrit du texte Unicode sur la sortie standard."""
        self.out.write(s.encode('utf-8', 'replace'))

    def flush(self):
        try:
            self.out.flush()
        except OSError:
            raise GwExit()

    def ansi(self, code):
        if self.ttyOut:
            self.emit('\033[' + code)

    def write(self, s):
        """Écrit un texte du BASIC en suivant la position du curseur."""
        if s == '':
            return
        raw = s.encode('latin-1', 'replace')
        try:
            text = raw.decode('utf-8')
            n = sum(1 for c in text if c >= ' ')
        except UnicodeDecodeError:
            text = raw.decode('cp437')
            n = len(s)
        self.emit(text)
        self.col += n
        while self.col > self.scrW:
            self.col -= self.scrW
            self.row = min(self.row + 1, self.vBot)

    def newLine(self):
        self.emit('\n')
        self.col = 0
        self.row = min(self.row + 1, self.vBot)

    def grNewLine(self):
        self.gCol = 0
        if self.gRow < 23:
            self.gRow += 1

    def grOut(self, s):
        for c in s:
            if c == '\r':
                self.grNewLine()
            elif c >= ' ':
                if self.gCol >= self.scrW:
                    self.grNewLine()
                self.gText.setdefault(self.gRow, {})[self.gCol] = (c, self.gFore)
                self.gCol += 1
        self.gDirty = True

    def graphText(self):
        """En mode graphique sur un terminal, le texte fait partie de l'image."""
        return self.inGraph and self.ttyOut

    def outS(self, s):
        if self.outF == 0:
            if self.graphText():
                self.grOut(s)
            else:
                self.write(s)
        elif self.outF == -1:
            write_file('LPT1.TXT', s, 'ab')
            self.lpCol += len(s)
        else:
            f = self.files[self.outF]
            self.fWrite(f, s)
            f['col'] += len(s)
            f['cnt'] += len(s)

    def outLn(self):
        if self.outF == 0:
            if self.graphText():
                self.grNewLine()
            else:
                self.newLine()
        elif self.outF == -1:
            write_file('LPT1.TXT', os.linesep, 'ab')
            self.lpCol = 0
        else:
            f = self.files[self.outF]
            self.fWrite(f, os.linesep)
            f['col'] = 0

    def fWrite(self, f, s):
        try:
            f['h'].write(s.encode('latin-1', 'replace'))
        except (OSError, ValueError):
            self.err(57)

    def outCol(self):
        if self.outF == 0:
            return self.gCol if self.graphText() else self.col
        if self.outF == -1:
            return self.lpCol
        return self.files[self.outF]['col']

    def outWidth(self):
        if self.outF == 0:
            return self.scrW
        return 80 if self.outF == -1 else 255

    @staticmethod
    def errText(n):
        return octets(ERRMSG.get(n) or 'Erreur non imprimable')

    def screenMsg(self, s):
        self.outF = 0
        if self.outCol() > 0:
            self.outLn()
        self.outS(s)
        self.outLn()

    def softErr(self, n):
        """Division par zéro et dépassement : un message, puis on continue."""
        if self.onErrLine != 0 and not self.inHandler:
            self.err(n)
        f = self.outF
        self.screenMsg(self.errText(n))
        self.outF = f

    def showFunctionKey(self):
        if self.inGraph or not self.ttyOut:
            return
        self.emit('\0337\033[25;1H\033[2K')
        if self.keyFunction:
            n = self.scrW // 8
            for i in range(1, n + 1):
                temp = self.keyList[i].replace('\r', '')[:6]
                self.emit('\033[0m%d\033[7m%s\033[0m' % (i % 10, to_unicode(temp)))
                if i < n:
                    self.emit(rep(' ', 7 - len(temp)))
        self.emit('\0338')

    def clearScreen(self):
        self.ansi('2J')
        self.ansi('%d;1H' % self.vTop)
        if not self.ttyOut and self.col > 0:
            self.emit('\n')
        self.row = self.vTop
        self.col = 0

    # ----- Image du mode graphique ---------------------------------------------

    def viewRect(self):
        if self.viewOn:
            return self.vx1, self.vy1, self.vx2, self.vy2
        return 0, 0, self.gw - 1, self.gh - 1

    # Les coordonnées des fonctions suivantes sont relatives à la fenêtre VIEW
    def putPixel(self, x, y, c):
        x1, y1, x2, y2 = self.viewRect()
        x += x1
        y += y1
        if x < x1 or y < y1 or x > x2 or y > y2:
            return
        self.pix[y * self.gw + x] = c
        self.gDirty = True

    def getPixel(self, x, y):
        x1, y1 = self.viewRect()[:2]
        x += x1
        y += y1
        if x < 0 or y < 0 or x >= self.gw or y >= self.gh:
            return 0
        return self.pix.get(y * self.gw + x, 0)

    def bar(self, x1, y1, x2, y2, c):
        vx1, vy1, vx2, vy2 = self.viewRect()
        left = max(x1 + vx1, vx1)
        right = min(x2 + vx1, vx2)
        if left > right:
            return
        for y in range(max(y1 + vy1, vy1), min(y2 + vy1, vy2) + 1):
            base = y * self.gw
            for p in range(base + left, base + right + 1):
                self.pix[p] = c
            self.gDirty = True

    def line(self, x1, y1, x2, y2, c):
        dx = abs(x2 - x1)
        dy = -abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        e = dx + dy
        for _ in range(200000):
            self.putPixel(x1, y1, c)
            if x1 == x2 and y1 == y2:
                break
            e2 = 2 * e
            if e2 >= dy:
                e += dy
                x1 += sx
            if e2 <= dx:
                e += dx
                y1 += sy

    def rectangle(self, x1, y1, x2, y2, c):
        self.line(x1, y1, x2, y1, c)
        self.line(x2, y1, x2, y2, c)
        self.line(x2, y2, x1, y2, c)
        self.line(x1, y2, x1, y1, c)

    def ellipse(self, x, y, a1, a2, rx, ry, c):
        if a2 < a1:
            a2 += 360
        steps = max(8, min(4000, int((rx + ry) * (a2 - a1) / 45)))
        px = py = None
        for i in range(steps + 1):
            t = math.radians(a1 + (a2 - a1) * i / steps)
            nx = round_i(x + rx * math.cos(t))
            ny = round_i(y - ry * math.sin(t))
            if px is None:
                self.putPixel(nx, ny, c)
            else:
                self.line(px, py, nx, ny, c)
            px, py = nx, ny

    @staticmethod
    def egaColor(v):
        """Couleur RVB d'une des 64 couleurs EGA."""
        r = ((v >> 2) & 1) * 170 + ((v >> 5) & 1) * 85
        g = ((v >> 1) & 1) * 170 + ((v >> 4) & 1) * 85
        b = (v & 1) * 170 + ((v >> 3) & 1) * 85
        return '%d;%d;%d' % (r, g, b)

    def resetPalette(self):
        self.palette = [0, 1, 2, 3, 4, 5, 20, 7, 56, 57, 58, 59, 60, 61, 62, 63]

    def renderGraph(self):
        """Affiche l'écran graphique dans le terminal : 80 colonnes sur 25
        lignes, deux points par caractère (demi-blocs, couleurs 24 bits)."""
        if not self.inGraph or not self.ttyOut or not self.gDirty:
            return
        self.gDirty = False
        self.gLast = time.time()
        bw = self.gw // 80
        bh = self.gh / 50
        sub = {}
        for p, c in self.pix.items():
            if c == 0:
                continue
            key = ((p % self.gw) // bw, int((p // self.gw) / bh))
            count = sub.setdefault(key, {})
            count[c] = count.get(c, 0) + 1

        # La couleur la plus fréquente du bloc, pour conserver les traits fins
        def color(x, y):
            count = sub.get((x, y))
            if not count:
                return self.egaColor(self.palette[self.gBack & 15])
            return self.egaColor(self.palette[max(count, key=count.get)])

        out = []
        textW = max(1, 80 // self.scrW)
        # Chaque rangée est positionnée : aucun saut de ligne, donc aucun défilement
        for row in range(25):
            out.append('\033[%d;1H' % (row + 1))
            texts = self.gText.get(row, {})
            for x in range(80):
                cell = x // textW
                if cell in texts:
                    if x % textW == 0:
                        ch, fore = texts[cell]
                        out.append('\033[48;2;%s;38;2;%sm%s' % (
                            self.egaColor(self.palette[self.gBack & 15]),
                            self.egaColor(self.palette[fore & 15]),
                            to_unicode(ch).ljust(textW)))
                    continue
                out.append('\033[38;2;%s;48;2;%sm▀' % (color(x, 2 * row), color(x, 2 * row + 1)))
            out.append('\033[0m')
        # Le curseur est placé là où le texte suivant sera écrit
        out.append('\033[%d;%dH' % (self.gRow + 1, self.gCol * textW + 1))
        self.emit(''.join(out))
        self.flush()

    # ----- Clavier --------------------------------------------------------------

    def rawMode(self, on):
        """Lecture touche par touche (termios sous Unix, msvcrt sous Windows)."""
        if not self.ttyIn or on == self.raw:
            return
        if termios is None:
            if msvcrt is not None:
                self.raw = on
            return
        try:
            fd = self.stdin.fd
            if self.ttySaved is None:
                self.ttySaved = termios.tcgetattr(fd)
            if on:
                mode = termios.tcgetattr(fd)
                mode[3] &= ~(termios.ICANON | termios.ECHO)
                mode[6][termios.VMIN] = 1
                mode[6][termios.VTIME] = 0
            else:
                mode = self.ttySaved
            termios.tcsetattr(fd, termios.TCSADRAIN, mode)
            self.raw = on
        except (termios.error, OSError):
            pass

    def restoreTerminal(self):
        try:
            self.rawMode(False)
            if self.ttyOut:
                self.emit('\033[0m')
            self.out.flush()
        except (OSError, ValueError):
            pass

    def interrupt(self, *args):
        self.breakFlag = True

    @staticmethod
    def mapKeys(s):
        """Convertit les séquences d'un terminal en touches étendues du PC."""
        keys = {'\033[A': '\0H', '\033[B': '\0P', '\033[C': '\0M', '\033[D': '\0K',
                '\033[H': '\0G', '\033[F': '\0O', '\033[2~': '\0R', '\033[3~': '\0S',
                '\033OP': '\0;', '\033OQ': '\0<', '\033OR': '\0=', '\033OS': '\0>',
                '\033[15~': '\0?', '\033[17~': '\0@', '\033[18~': '\0A', '\033[19~': '\0B',
                '\033[20~': '\0C', '\033[21~': '\0D', '\n': '\r', '\x7f': '\x08'}
        pattern = '|'.join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
        return re.sub(pattern, lambda m: keys[m.group(0)], s)

    def readKeys(self):
        """Lit les touches disponibles, sans attendre."""
        if msvcrt is not None:
            s = ''
            while msvcrt.kbhit():
                c = msvcrt.getwch()
                if c in ('\0', '\xe0'):
                    s += '\0' + msvcrt.getwch()
                else:
                    s += octets(c)
            return s
        if not self.stdin.ready(0):
            return ''
        return self.mapKeys(self.stdin.read(64))

    def pollKey(self):
        if not self.raw:
            return
        s = self.readKeys()
        fkeys = {72: 11, 75: 12, 77: 13, 80: 14}
        i = 0
        while i < len(s):
            c = s[i]
            e = ''
            k = 0
            if c == '\0' and i + 1 < len(s):
                i += 1
                e = s[i]
                o = ord(e)
                k = o - 58 if 59 <= o <= 68 else fkeys.get(o, 0)
            if k > 0 and self.evSt.get(k):
                self.evPend[k] = True
            elif c == '\x03':
                self.breakFlag = True
            elif len(self.keyBuf) < 18:
                self.keyBuf += c + e
            i += 1

    def readChar(self):
        """Lit un caractère d'une entrée qui n'est pas en mode brut."""
        c = self.stdin.read(1)
        return '\r' if c == '\n' else c

    def inkey(self):
        self.flush()
        if self.ttyIn:
            self.rawMode(True)
            self.pollKey()
            if self.inGraph and time.time() - self.gLast > 0.1:
                self.renderGraph()
            if self.keyBuf == '':
                time.sleep(0.001)
        elif self.keyBuf == '':
            c = self.readChar()
            if c == '':
                # Évite une boucle sans fin quand l'entrée redirigée est épuisée
                self.eofCount += 1
                if self.eofCount > 10000:
                    raise GwExit()
            self.keyBuf = c
        if self.keyBuf == '':
            return ''
        n = 2 if self.keyBuf[0] == '\0' else 1
        k, self.keyBuf = self.keyBuf[:n], self.keyBuf[n:]
        return k

    def getKey(self):
        self.renderGraph()
        self.flush()
        while self.keyBuf == '':
            if self.ttyIn:
                self.rawMode(True)
            if self.ttyIn and self.raw:
                if self.stdin.ready(0.1):
                    self.pollKey()
            else:
                self.keyBuf = self.readChar()
                if self.keyBuf == '':
                    raise GwExit()
            if self.breakFlag:
                return '\x03'
        c, self.keyBuf = self.keyBuf[0], self.keyBuf[1:]
        return c

    def editLine(self):
        """Lit une ligne au clavier. Retourne None après Ctrl+C."""
        self.renderGraph()
        self.rawMode(False)
        self.keyBuf = ''
        self.flush()
        if self.ttyIn and msvcrt is None:
            while not self.breakFlag and not self.stdin.ready(0.2):
                pass
        if self.breakFlag:
            self.breakFlag = False
            return None
        s = self.stdin.readline()
        if s is None:
            raise GwExit()
        s = s.rstrip('\r\n')
        if not self.ttyIn:
            self.emit(to_unicode(s) + '\n')
        if not self.graphText():
            self.col = 0
            self.row = min(self.row + 1, self.vBot)
        return s[:254]

    # ----- Valeurs numériques ---------------------------------------------------

    def fix(self, x, t):
        if abs(x) > MAX_NUM:
            self.softErr(6)
            x = -MAX_NUM if x < 0 else MAX_NUM
        if t == '%' and (x < -32768 or x > 32767):
            t = '!'
        if t == '!':
            x = sng(x)
        self.vn = x
        self.vt = t

    def fixI(self, i):
        self.fix(i, '%')

    def needNum(self):
        if self.vt == '$':
            self.err(13)

    def setStr(self, s):
        self.vs = s
        self.vt = '$'

    def toInt(self):
        if self.vt == '$':
            self.err(13)
        return self.cint(self.vn)

    def toByte(self):
        i = self.toInt()
        if i < 0 or i > 255:
            self.err(5)
        return i

    @staticmethod
    def numToStr(x, t):
        """Conversion d'un nombre en texte selon les règles du GW-BASIC :
        7 chiffres en simple précision, 16 en double précision."""
        neg = x < 0
        if neg:
            x = -x
        if t == '%':
            s = str(round_i(x))
        elif x == 0:
            s = '0'
        else:
            p = 16 if t == '#' else 7
            # 18 chiffres significatifs : x = 0,D x 10^(e+1)
            mantissa, exp = ('%.17e' % x).split('e')
            d = mantissa.replace('.', '')
            e = int(exp)
            if len(d) > p:
                up = d[p] >= '5'
                d = d[:p]
                if up:
                    d = str(int(d) + 1).zfill(p)
                    if len(d) > p:
                        d = d[:p]
                        e += 1
            d = d.rstrip('0') or '0'
            n = len(d)
            k = e + 1
            if k > p or (k <= 0 and n - k > p):
                s = d[0]
                if n > 1:
                    s += '.' + d[1:]
                s += ('D' if t == '#' else 'E') + ('-' if k < 1 else '+') + '%02d' % abs(k - 1)
            elif k <= 0:
                s = '.' + '0' * -k + d
            elif n <= k:
                s = d + '0' * (k - n)
            else:
                s = d[:k] + '.' + d[k:]
        return ('-' if neg else ' ') + s

    def scanNum(self, s, p, lenient):
        """Lecture d'un nombre (constante, VAL, INPUT, READ) à partir de la
        position p. Retourne (lu, valeur, type, position suivante). En mode
        « lenient », les espaces sont ignorés et le signe est permis."""
        n = len(s)

        def ch():
            nonlocal p
            if lenient:
                while p < n and (s[p] == ' ' or s[p] == '\t'):
                    p += 1
            return upper(s[p]) if p < n else '\0'

        x = 0
        t = '!'
        neg = found = False
        p0 = p
        c = ch()
        if lenient and (c == '+' or c == '-'):
            neg = c == '-'
            p += 1
            c = ch()
        if c == '&':
            p += 1
            c = ch()
            base = 8
            if c == 'H':
                base = 16
                p += 1
            elif c == 'O':
                p += 1
            v = 0
            while True:
                i = '0123456789ABCDEF'.find(ch())
                if i < 0 or i >= base:
                    break
                v = v * base + i
                p += 1
                found = True
                if v > 65535:
                    self.err(6)
            x = signed16(v)
            t = '%'
        else:
            m = ''
            dot = expS = False
            dig = frac = expV = 0
            while True:
                c = ch()
                if c in DIGITS:
                    found = True
                    if m == '' and c == '0':
                        if dot:
                            frac += 1
                    elif len(m) < 20:
                        m += c
                        if dot:
                            frac += 1
                    elif not dot:
                        frac -= 1
                    if m != '':
                        dig += 1
                elif c == '.' and not dot:
                    dot = True
                else:
                    break
                p += 1
            if found and (c == 'E' or c == 'D'):
                i = p
                p += 1
                expNeg = False
                c = ch()
                if c == '+' or c == '-':
                    expNeg = c == '-'
                    p += 1
                if ch() in DIGITS:
                    expS = True
                    if upper(s[i]) == 'D':
                        t = '#'
                    d = ch()
                    while d in DIGITS:
                        if expV < 1000:
                            expV = expV * 10 + int(d)
                        p += 1
                        d = ch()
                    if expNeg:
                        expV = -expV
                else:
                    p = i
            c = ch()
            if not lenient and c in ('%', '!', '#'):
                t = c
                p += 1
            elif not expS:
                if dig > 7:
                    t = '#'
                elif not dot:
                    t = '%'
            if m != '':
                expV -= frac
                if len(m) + expV > 39:
                    self.softErr(6)
                    x = MAX_NUM
                elif len(m) + expV >= -38:
                    x = float('%sE%d' % (m, expV))
                if x > MAX_NUM:
                    x = MAX_NUM
            if t == '%' and x > 32767:
                if c == '%' and not lenient:
                    self.err(6)
                t = '!'
        if not found:
            p = p0
        if neg:
            x = -x
        if t == '%':
            x = self.cint(x)
        elif t == '!':
            x = sng(x)
        return found, x, t, p

    # ----- Variables et tableaux ------------------------------------------------

    SIZES = {'%': 2, '!': 4, '#': 8, '$': 4}

    def makeArr(self, name, dims):
        t = name[-1]
        count = 1
        for d in dims:
            if d < self.optBase:
                self.err(9)
            count *= d - self.optBase + 1
            if count * self.SIZES[t] > 65520:
                self.err(7)
        a = Store()
        a.type = t
        a.dim = dims
        a.count = count
        self.arrays[name] = a
        return a

    def varRef(self, name):
        t = name[-1]
        if name not in self.vars.d:
            self.vars.d[name] = '' if t == '$' else 0
        return Ref(self.vars, name, t)

    def getVarRef(self):
        """Analyse d'une référence de variable (scalaire ou élément de tableau)."""
        if self.nextCh() not in ALPHA:
            self.synErr()
        k = self.readName()
        c = self.cur()
        if c != '(' and c != '[':
            return self.varRef(k)
        self.currPos += 1
        sub = []
        while True:
            if len(sub) >= MAX_DIM:
                self.err(9)
            self.evaluate()
            sub.append(self.toInt())
            if not self.accept(','):
                break
        if not (self.accept(')') or self.accept(']')):
            self.synErr()
        a = self.arrays.get(k)
        if a is None:
            a = self.makeArr(k, [10] * len(sub))
        if len(a.dim) != len(sub):
            self.err(9)
        idx = 0
        for n, dim in zip(sub, a.dim):
            if n < self.optBase or n > dim:
                self.err(9)
            idx = idx * (dim - self.optBase + 1) + n - self.optBase
        return Ref(a, idx, k[-1])

    def loadRef(self, r):
        self.vt = r.t
        if r.t == '$':
            self.vs = r.get()
        else:
            self.vn = r.get()

    def storeNum(self, r, x):
        if r.t == '%':
            r.set(self.cint(x))
        elif r.t == '!':
            r.set(sng(x))
        else:
            r.set(x)

    def storeVal(self, r):
        """Range l'accumulateur dans la variable."""
        if (r.t == '$') != (self.vt == '$'):
            self.err(13)
        if r.t == '$':
            r.set(self.vs)
        else:
            self.storeNum(r, self.vn)

    # Accès aux octets d'un tableau numérique (GET, PUT et PALETTE USING)
    PACK = {'%': ('<h', 2), '!': ('<f', 4), '#': ('<d', 8)}

    def getByte(self, a, o):
        f, size = self.PACK[a.type]
        return struct.pack(f, a.d.get(o // size, 0))[o % size]

    def setByte(self, a, o, b):
        f, size = self.PACK[a.type]
        i = o // size
        data = bytearray(struct.pack(f, a.d.get(i, 0)))
        data[o % size] = b & 255
        a.d[i] = struct.unpack(f, bytes(data))[0]

    def getInt(self, a, o):
        return signed16(self.getByte(a, o) | (self.getByte(a, o + 1) << 8))

    # ----- Fichiers -------------------------------------------------------------

    def fPeek(self, n):
        f = self.files[n]
        if f['look'] is None:
            f['look'] = f['h'].read(1).decode('latin-1') or '\x1a'
        return f['look']

    def fGet(self, n):
        c = self.fPeek(n)
        if c != '\x1a':
            self.files[n]['look'] = None
            self.files[n]['cnt'] += 1
        return c

    def fEof(self, n):
        return self.fPeek(n) == '\x1a'

    def checkFile(self, n, m):
        if n < 1 or n > MAX_FILE or n not in self.files:
            self.err(52)
        mode = self.files[n]['mode']
        if ((m == 'I' and mode != 'I') or (m == 'O' and mode != 'O' and mode != 'A') or
                (m == 'R' and mode != 'R')):
            self.err(54)
        return n

    def fileLength(self, n):
        h = self.files[n]['h']
        h.flush()
        return os.fstat(h.fileno()).st_size

    def closeFile(self, n):
        f = self.files.get(n)
        if f is None:
            return
        try:
            f['h'].close()
        except OSError:
            pass
        if f['mode'] == 'R':
            self.dropFields(n, None)
        del self.files[n]

    def closeAll(self):
        for n in list(self.files):
            self.closeFile(n)

    def dropFields(self, n, ident):
        self.fields = [f for f in self.fields
                       if not ((n == 0 or f['f'] == n) and (ident is None or f['ref'].id() == ident))]

    @staticmethod
    def ioError(path):
        """Code d'erreur BASIC selon la cause d'un échec d'accès au système."""
        if path == '':
            return 76
        folder = os.path.dirname(path) or '.'
        if not os.path.isdir(folder):
            return 76
        if os.path.isdir(path):
            return 75
        if not os.path.exists(path):
            return 53 if os.access(folder, os.W_OK) else 70
        return 70

    @staticmethod
    def findFile(name):
        """Sous DOS les noms ne tiennent pas compte de la casse."""
        if os.path.exists(name):
            return name
        folder = os.path.dirname(name) or '.'
        base = os.path.basename(name).lower()
        try:
            for n in sorted(os.listdir(folder)):
                if n.lower() == base:
                    return os.path.join(folder, n)
        except (OSError, ValueError):
            pass
        return name

    # ----- Mémoire simulée et nombres au format Microsoft -----------------------

    def peekB(self, a):
        return self.mem.get(a & 0xFFFF, 0)

    def pokeB(self, a, b):
        self.mem[a & 0xFFFF] = b & 255

    @staticmethod
    def mbfToNum(s, n):
        e = ord(s[n])
        if e == 0:
            return 0
        m = 0
        for i in range(n):
            m = (m + (ord(s[i]) | 0x80 if i == n - 1 else ord(s[i]))) / 256
        m *= 2.0 ** (e - 128)
        return -m if ord(s[n - 1]) & 0x80 else m

    @staticmethod
    def numToMbf(x, n):
        s = [0] * (n + 1)
        if x != 0:
            neg = x < 0
            x = abs(x)
            e = 128
            while x >= 1:
                x /= 2
                e += 1
            while x < 0.5:
                x *= 2
                e -= 1
            if 0 < e < 256:
                for i in range(n - 1, -1, -1):
                    x *= 256
                    b = int(x)
                    x -= b
                    s[i] = b
                s[n - 1] = (s[n - 1] & 0x7F) | (0x80 if neg else 0)
                s[n] = e
        return ''.join(map(chr, s))

    def doRnd(self, x):
        """Générateur aléatoire du GW-BASIC (congruentiel sur 24 bits)."""
        if x < 0:
            v = struct.unpack('<I', struct.pack('<f', x))[0]
            self.rndX = (v & 0xFFFF) | ((((v >> 16) & 0x7F) | ((v >> 24) & 0x80)) << 16)
        if x != 0:
            self.rndX = (self.rndX * 214013 + 2531011) % 16777216
        return self.rndX / 16777216

    # ----- Coordonnées graphiques -----------------------------------------------

    def sx(self, x):
        return x - self.vox

    def sy(self, y):
        return y - self.voy

    def gColor(self, c):
        if self.gMode == 1:
            return (0, 3, 5, 15)[c & 3]
        if self.gMode == 2:
            return 15 if c != 0 else 0
        return c & 15

    def logColor(self, p):
        i = 0
        while i < 15 and self.gColor(i) != p:
            i += 1
        return i

    def vWid(self):
        return self.vx2 - self.vx1 + 1 if self.viewOn else self.gw

    def vHgt(self):
        return self.vy2 - self.vy1 + 1 if self.viewOn else self.gh

    @staticmethod
    def clip(x):
        return round_i(max(-32000, min(32000, x)))

    def mapX(self, x):
        if self.winOn:
            x = (x - self.wx1) * (self.vWid() - 1) / (self.wx2 - self.wx1) + self.vox
        return self.clip(x)

    def mapY(self, y):
        if self.winOn:
            d = y - self.wy1 if self.winScr else self.wy2 - y
            y = d * (self.vHgt() - 1) / (self.wy2 - self.wy1) + self.voy
        return self.clip(y)

    def unX(self, p):
        if not self.winOn:
            return p
        return (p - self.vox) * (self.wx2 - self.wx1) / max(1, self.vWid() - 1) + self.wx1

    def unY(self, p):
        if not self.winOn:
            return p
        v = (p - self.voy) * (self.wy2 - self.wy1) / max(1, self.vHgt() - 1)
        return v + self.wy1 if self.winScr else self.wy2 - v

    @staticmethod
    def secs():
        t = time.time()
        d = time.localtime(t)
        return d.tm_hour * 3600 + d.tm_min * 60 + d.tm_sec + math.floor((t % 1) * 100) / 100

    def ptrKey(self, ident):
        """VARPTR : clé de 16 bits identifiant l'adresse d'une variable."""
        if ident not in self.ptrKeys:
            self.ptrKeys[ident] = (0x1000 + 8 * len(self.ptrKeys)) & 0xFFFF
        return self.ptrKeys[ident]

    def subRef(self, s, i):
        """Variable désignée dans une chaîne DRAW ou PLAY par VARPTR$ ou par
        nom. Retourne (référence ou None, position suivante)."""
        r = None
        n = len(s)
        if i + 2 < n and s[i] in '\x02\x03\x04\x08':
            r = self.varPtrs.get(s[i:i + 3])
            i += 3
        else:
            k = ''
            while i < n and (upper(s[i]) in NAME_CHARS or s[i] in '%!#$'):
                k += upper(s[i])
                i += 1
            if k != '' and k[0] in ALPHA:
                if k[-1] not in '%!#$':
                    k += self.defT.get(k[0], '!')
                if k in self.vars.d:
                    r = self.varRef(k)
        if i < n and s[i] == ';':
            i += 1
        return r, i

    def subNum(self, s, i):
        r, i = self.subRef(s, i)
        return (self.cint(r.get()) if r and r.t != '$' else 0), i

    def envGet(self, n):
        n = upper(n)
        if n in self.env:
            return self.env[n]
        if n == '' or '=' in n or '\0' in n:
            return ''
        return from_os(os.environ.get(to_path(n), ''))[:255]

    # ----- Évaluation des expressions -------------------------------------------

    def evaluate(self):
        self.evDepth += 1
        if self.evDepth > 30:
            self.err(7)
        self.evalLog(0)
        self.evDepth -= 1

    def evalS(self):
        self.evaluate()
        if self.vt != '$':
            self.err(13)
        return self.vs

    def evalN(self):
        self.evaluate()
        self.needNum()
        return self.vn

    def evalI(self):
        self.evaluate()
        return self.toInt()

    def evalB(self):
        self.evaluate()
        return self.toByte()

    LOG_OPS = (kIMP, kEQV, kXOR, kOR, kAND)

    def evalLog(self, lev):
        """AND, OR, XOR, EQV et IMP (NOT est traité comme opérande)."""
        if lev == 4:
            self.evalRel()
        else:
            self.evalLog(lev + 1)
        op = self.LOG_OPS[lev]
        while self.acceptTok(op):
            a = self.toInt()
            if lev == 4:
                self.evalRel()
            else:
                self.evalLog(lev + 1)
            b = self.toInt()
            if lev == 0:
                a = ~a | b
            elif lev == 1:
                a = ~(a ^ b)
            elif lev == 2:
                a ^= b
            elif lev == 3:
                a |= b
            else:
                a &= b
            self.fixI(a)

    def evalRel(self):
        """Opérateurs relationnels : = <> >< < > <= =< >= =>"""
        self.evalAdd()
        while True:
            op = 0
            while True:
                c = self.nextCh()
                if c == '<':
                    op |= 1
                elif c == '=':
                    op |= 2
                elif c == '>':
                    op |= 4
                else:
                    break
                self.currPos += 1
            if op == 0:
                return
            if self.vt == '$':
                left = self.vs
                self.evalAdd()
                if self.vt != '$':
                    self.err(13)
                d = compare(left, self.vs)
            else:
                left = self.vn
                self.evalAdd()
                self.needNum()
                d = compare(left, self.vn)
            cmp = 1 if d < 0 else (2 if d == 0 else 4)
            self.fixI(-1 if op & cmp else 0)

    def evalAdd(self):
        self.evalMod()
        while True:
            c = self.nextCh()
            if c != '+' and c != '-':
                return
            self.currPos += 1
            if self.vt == '$':
                if c == '-':
                    self.err(13)
                left = self.vs
                self.evalMod()
                if self.vt != '$':
                    self.err(13)
                if len(left) + len(self.vs) > 255:
                    self.err(15)
                self.vs = left + self.vs
            else:
                left = self.vn
                leftT = self.vt
                self.evalMod()
                self.needNum()
                self.fix(left + self.vn if c == '+' else left - self.vn, max_t(leftT, self.vt))

    def evalMod(self):
        self.evalIntDiv()
        while self.acceptTok(kMOD):
            a = self.toInt()
            self.evalIntDiv()
            self.intResult(a, self.toInt(), True)

    def evalIntDiv(self):
        self.evalMul()
        while self.nextCh() == '\\':
            self.currPos += 1
            a = self.toInt()
            self.evalMul()
            self.intResult(a, self.toInt(), False)

    def intResult(self, a, b, isMod):
        if b == 0:
            self.softErr(11)
            self.fixI(-32768 if a < 0 else 32767)
        else:
            self.fixI(tmod(a, b) if isMod else tdiv(a, b))

    def evalMul(self):
        self.evalNeg()
        while True:
            c = self.nextCh()
            if c != '*' and c != '/':
                return
            self.currPos += 1
            self.needNum()
            left = self.vn
            leftT = self.vt
            self.evalNeg()
            self.needNum()
            if c == '*':
                self.fix(left * self.vn, max_t(leftT, self.vt))
            else:
                t = '#' if max_t(leftT, self.vt) == '#' else '!'
                if self.vn == 0:
                    self.softErr(11)
                    self.fix(-MAX_NUM if left < 0 else MAX_NUM, t)
                else:
                    self.fix(left / self.vn, t)

    def evalNeg(self):
        c = self.nextCh()
        if c == '-':
            self.currPos += 1
            self.evalNeg()
            self.needNum()
            self.fix(-self.vn, self.vt)
        elif c == '+':
            self.currPos += 1
            self.evalNeg()
        else:
            self.evalPow()

    def doPow(self, x, y):
        if y == 0:
            return 1
        if x == 0:
            if y > 0:
                return 0
            self.softErr(11)
            return MAX_NUM
        x = float(x)
        neg = False
        if x < 0:
            if math.floor(y) != y:
                self.err(5)
            x = -x
            neg = math.fmod(abs(y), 2) != 0
        t = y * math.log(x)
        if t > 88.03:
            self.softErr(6)
            r = MAX_NUM
        elif t < -104:
            r = 0
        elif math.floor(y) == y and abs(y) <= 64:
            n = int(abs(y))
            r = 1.0
            b = x
            while n > 0:
                if n & 1:
                    r *= b
                b *= b
                n >>= 1
            if y < 0:
                r = 1 / r
        else:
            r = math.exp(t)
        return -r if neg else r

    def evalPow(self):
        self.evalPrimary()
        while self.nextCh() == '^':
            self.currPos += 1
            self.needNum()
            left = self.vn
            leftT = self.vt
            c = self.nextCh()
            if c == '-' or c == '+':
                self.evalNeg()
            else:
                self.evalPrimary()
            self.needNum()
            t = '#' if max_t(leftT, self.vt) == '#' else '!'
            self.fix(self.doPow(left, self.vn), t)

    def evalPrimary(self):
        c = self.nextCh()
        if c in ALPHA:
            self.loadRef(self.getVarRef())
        elif c in DIGITS or c == '.' or c == '&':
            found, x, t, self.currPos = self.scanNum(self.currLine, self.currPos, False)
            if not found:
                self.synErr()
            self.vn = x
            self.vt = t
        elif c == '"':
            self.setStr(self.quoted())
        elif c == '(':
            self.currPos += 1
            self.evaluate()
            self.expect(')')
        elif c >= '\x81':
            t = self.tokAt(self.currPos)
            self.skipTok()
            self.evalFunc(t)
        elif c == '\0' or c == ':':
            self.err(22)
        else:
            self.synErr()

    def quoted(self):
        """Lit une constante chaîne à partir du guillemet courant."""
        self.currPos += 1
        p = self.currPos
        q = self.currLine.find('"', p)
        if q < 0:
            self.currPos = len(self.currLine)
            return self.currLine[p:]
        self.currPos = q + 1
        return self.currLine[p:q]

    def callFn(self):
        """Appel d'une fonction définie par DEF FN."""
        if self.nextCh() not in ALPHA:
            self.synErr()
        k = self.readName()
        if k not in self.fns:
            self.err(18)
        if self.fnDepth >= 8:
            self.err(7)
        args = []
        if self.accept('('):
            while True:
                if len(args) >= MAX_PARM:
                    self.synErr()
                self.evaluate()
                args.append((self.vt, self.vs if self.vt == '$' else self.vn))
                if not self.accept(','):
                    break
            self.expect(')')
        save = self.currLine, self.currLinePtr, self.currPos
        old = []
        self.fnDepth += 1
        try:
            self.loadLine(self.fns[k][0])
            self.currPos = self.fns[k][1]
            n = 0
            if self.accept('('):
                while True:
                    if n >= len(args):
                        self.synErr()
                    r = self.getVarRef()
                    if (r.t == '$') != (args[n][0] == '$'):
                        self.err(13)
                    old.append((r, r.get()))
                    if r.t == '$':
                        r.set(args[n][1])
                    else:
                        self.storeNum(r, args[n][1])
                    n += 1
                    if not self.accept(','):
                        break
                self.expect(')')
            if n != len(args):
                self.synErr()
            self.expect('=')
            self.evaluate()
        finally:
            for r, v in reversed(old):
                r.set(v)
            self.currLine, self.currLinePtr, self.currPos = save
            self.fnDepth -= 1
        t = k[-1]
        if (self.vt == '$') != (t == '$'):
            self.err(13)
        if self.vt != '$':
            if t == '%':
                self.fixI(self.cint(self.vn))
            else:
                self.fix(self.vn, t)

    def dollar(self):
        if self.cur() != '$':
            self.synErr()
        self.currPos += 1

    def evalFunc(self, t):
        """Fonctions prédéfinies."""
        if t == kFN:
            self.callFn()
        elif t == kNOT:
            self.evalRel()
            self.fixI(~self.toInt())
        elif t == kERL:
            self.fix(self.errLin, '!')
        elif t == kERR:
            self.fixI(self.errNum)
        elif t == kCSRLIN:
            self.fixI(self.gRow + 1 if self.graphText() else self.row)
        elif t == kINKEY:
            self.setStr(self.inkey())
        elif t == kTIMER:
            self.fix(self.secs(), '!')
        elif t == kPMAP:
            self.expect('(')
            x = self.evalN()
            self.expect(',')
            n = self.evalI()
            self.expect(')')
            if n == 0:
                self.fixI(self.mapX(x))
            elif n == 1:
                self.fixI(self.mapY(x))
            elif n == 2:
                self.fix(self.unX(self.clip(x)), '!')
            elif n == 3:
                self.fix(self.unY(self.clip(x)), '!')
            else:
                self.err(5)
        elif t == kDATE:
            self.setStr(time.strftime('%m-%d-%Y'))
        elif t == kTIME:
            self.setStr(time.strftime('%H:%M:%S'))
        elif t == kERDEV:
            if self.cur() == '$':
                self.currPos += 1
                self.setStr('')
            else:
                self.fixI(0)
        elif t == kENVIRON:
            self.dollar()
            self.expect('(')
            self.evaluate()
            self.expect(')')
            if self.vt == '$':
                self.setStr(self.envGet(self.vs))
            else:
                n = self.toInt()
                items = list(os.environ.items())
                self.setStr(from_os('%s=%s' % items[n - 1])[:255] if 1 <= n <= len(items) else '')
        elif t == kINPUT:  # INPUT$(n[,#f])
            self.dollar()
            self.expect('(')
            n = self.evalB()
            if n == 0:
                self.err(5)
            k = 0
            if self.accept(','):
                self.accept('#')
                k = self.checkFile(self.evalI(), 'I')
            self.expect(')')
            s = ''
            for _ in range(n):
                if k > 0:
                    if self.fEof(k):
                        self.err(62)
                    s += self.fGet(k)
                else:
                    s += self.getKey()
            self.setStr(s)
        elif t == kSTRING:
            self.expect('(')
            n = self.evalB()
            self.expect(',')
            self.evaluate()
            if self.vt == '$':
                if self.vs == '':
                    self.err(5)
                c = self.vs[0]
            else:
                c = chr(self.toByte())
            self.expect(')')
            self.setStr(rep(c, n))
        elif t == kINSTR:
            self.expect('(')
            self.evaluate()
            n = 1
            if self.vt != '$':
                n = self.toInt()
                if n < 1 or n > 255:
                    self.err(5)
                self.expect(',')
                self.evalS()
            s = self.vs
            self.expect(',')
            find = self.evalS()
            self.expect(')')
            i = 0
            if n <= len(s):
                i = n if find == '' else s.find(find, n - 1) + 1
            self.fixI(i)
        elif t == kLEFT or t == kRIGHT or t == kMID:
            self.expect('(')
            s = self.evalS()
            self.expect(',')
            n = self.evalB()
            i = 255
            if t == kMID:
                if n == 0:
                    self.err(5)
                if self.accept(','):
                    i = self.evalB()
            self.expect(')')
            if t == kLEFT:
                self.setStr(copy(s, 1, n))
            elif t == kRIGHT:
                self.setStr(s if n >= len(s) else copy(s, len(s) - n + 1, n))
            else:
                self.setStr(copy(s, n, i))
        elif t == kRND:
            x = 1
            if self.accept('('):
                x = self.evalN()
                self.expect(')')
            self.fix(self.doRnd(x), '!')
        elif t == kPOINT:
            self.expect('(')
            x = self.evalN()
            if self.accept(','):
                y = self.evalN()
                self.expect(')')
                if not self.inGraph:
                    self.err(5)
                i = self.sx(self.mapX(x))
                n = self.sy(self.mapY(y))
                if i < 0 or n < 0 or i >= self.gw or n >= self.gh:
                    self.fixI(-1)
                else:
                    self.fixI(self.logColor(self.getPixel(i, n)))
            else:
                self.expect(')')
                n = round_i(x)
                if n == 0:
                    self.fixI(self.glx)
                elif n == 1:
                    self.fixI(self.gly)
                elif n == 2:
                    self.fix(self.unX(self.glx), '!')
                elif n == 3:
                    self.fix(self.unY(self.gly), '!')
                else:
                    self.err(5)
        elif t == kSCREEN:  # SCREEN(ligne,colonne[,z])
            self.expect('(')
            n = self.evalI()
            self.expect(',')
            k = self.evalI()
            i = 0
            if self.accept(','):
                i = self.evalI()
            self.expect(')')
            if n < 1 or n > 25 or k < 1 or k > self.scrW:
                self.err(5)
            self.fixI(7 if i != 0 else 32)
        elif t == kVARPTR:
            isStr = self.cur() == '$'
            if isStr:
                self.currPos += 1
            self.expect('(')
            if not isStr and self.accept('#'):
                n = self.checkFile(self.evalI(), ' ')
                self.expect(')')
                self.fix(self.ptrKey('#%d' % n), '!')
                return
            r = self.getVarRef()
            self.expect(')')
            h = self.ptrKey(r.id())
            if not isStr:
                self.fix(h, '!')
            else:
                codes = {'%': '\x02', '$': '\x03', '!': '\x04', '#': '\x08'}
                s = codes[r.t] + chr(h & 255) + chr(h >> 8)
                self.varPtrs[s] = r
                self.setStr(s)
        elif t == kUSR:
            if self.cur() in DIGITS:
                self.currPos += 1
            self.expect('(')
            self.evaluate()
            self.expect(')')
            self.err(5)  # Pas de langage machine
        elif t == kIOCTL:
            if self.cur() == '$':
                self.currPos += 1
            self.expect('(')
            self.accept('#')
            self.checkFile(self.evalI(), ' ')
            self.expect(')')
            self.err(5)
        elif t in (kLTRIM, kLTRIM + 1, kTRIM):
            self.expect('(')
            s = self.evalS()
            self.expect(')')
            if t != kLTRIM + 1:
                s = lt(s)
            if t != kLTRIM:
                s = rt(s)
            self.setStr(s)
        elif t in (kPLAY, kPEN, 160, kSTRIG, kEXTERR):
            self.expect('(')
            n = self.evalI()
            self.expect(')')
            if n < 0 or (t == 160 and n > 3) or (t == kSTRIG and n > 7) or (t == kEXTERR and n > 3):
                self.err(5)
            self.fixI(0)
        elif 131 <= t <= 134 or 136 <= t <= 158 or 162 <= t <= 164 or 205 <= t <= 210:
            self.numericFunc(t)
        else:
            self.synErr()

    def numericFunc(self, t):
        """Fonctions à un seul paramètre."""
        self.expect('(')
        if 162 <= t <= 164:
            self.accept('#')
        self.evaluate()
        self.expect(')')
        if t in (kLEN, kVAL, 148, 205, 206, 207):
            if self.vt != '$':
                self.err(13)
        elif t != kFRE and self.vt == '$':
            self.err(13)
        x = 0 if self.vt == '$' else self.vn
        if t == 131:      # SGN
            self.fixI(compare(x, 0))
        elif t == 132:    # INT
            self.fix(math.floor(x), self.vt)
        elif t == 133:    # ABS
            self.fix(abs(x), self.vt)
        elif t == 134:    # SQR
            if x < 0:
                self.err(5)
            self.fix(math.sqrt(x), '!')
        elif t == 136:    # SIN
            self.fix(math.sin(x), '!')
        elif t == 137:    # LOG
            if x <= 0:
                self.err(5)
            self.fix(math.log(x), '!')
        elif t == 138:    # EXP
            if x > 88.02969:
                self.softErr(6)
                self.fix(MAX_NUM, '!')
            else:
                self.fix(math.exp(x), '!')
        elif t == 139:    # COS
            self.fix(math.cos(x), '!')
        elif t == 140:    # TAN
            self.fix(MAX_NUM if math.cos(x) == 0 else math.sin(x) / math.cos(x), '!')
        elif t == 141:    # ATN
            self.fix(math.atan(x), '!')
        elif t == kFRE:
            self.fix(60000, '!')
        elif t == 143:    # INP
            self.fixI(255)
        elif t == 144:    # POS
            self.fixI((self.gCol if self.graphText() else self.col) + 1)
        elif t == kLEN:
            self.fixI(len(self.vs))
        elif t == 146:    # STR$
            self.setStr(self.numToStr(x, self.vt))
        elif t == kVAL:
            found, v, vt, _ = self.scanNum(self.vs, 0, True)
            if found:
                self.fix(v, vt)
            else:
                self.fix(0, '!')
        elif t == 148:    # ASC
            if self.vs == '':
                self.err(5)
            self.fixI(ord(self.vs[0]))
        elif t == 149:    # CHR$
            self.setStr(chr(self.toByte()))
        elif t == 150:    # PEEK
            self.fixI(self.peekB(word(x)))
        elif t == 151:    # SPACE$
            self.setStr(rep(' ', self.toByte()))
        elif t == 152 or t == kHEX:
            n = round_i(x)
            if n < -32768 or n > 65535:
                self.err(6)
            if n < 0:
                n += 65536
            self.setStr(('%X' if t == kHEX else '%o') % n)
        elif t == 154:    # LPOS
            self.fixI(self.lpCol + 1)
        elif t == 155:    # CINT
            self.fixI(self.cint(x))
        elif t == 156:    # CSNG
            self.fix(x, '!')
        elif t == 157:    # CDBL
            self.fix(x, '#')
        elif t == 158:    # FIX
            self.fix(math.ceil(x) if x < 0 else math.floor(x), self.vt)
        elif t == 162:    # EOF
            n = self.checkFile(self.toInt(), ' ')
            mode = self.files[n]['mode']
            if mode == 'I':
                self.fixI(-1 if self.fEof(n) else 0)
            elif mode == 'R':
                self.fixI(-1 if self.files[n]['eof'] else 0)
            else:
                self.fixI(0)
        elif t == 163 or t == 164:  # LOC et LOF
            n = self.checkFile(self.toInt(), ' ')
            if t == 164:
                self.fix(self.fileLength(n), '!')
            elif self.files[n]['mode'] == 'R':
                self.fix(self.files[n]['rec'], '!')
            else:
                self.fix(self.files[n]['cnt'] // 128, '!')
        elif t == 205:    # CVI
            if len(self.vs) < 2:
                self.err(5)
            self.fixI(signed16(ord(self.vs[0]) + ord(self.vs[1]) * 256))
        elif t == 206:    # CVS
            if len(self.vs) < 4:
                self.err(5)
            self.fix(self.mbfToNum(self.vs, 3), '!')
        elif t == 207:    # CVD
            if len(self.vs) < 8:
                self.err(5)
            self.fix(self.mbfToNum(self.vs, 7), '#')
        elif t == kMKI:
            n = self.toInt()
            self.setStr(chr(n & 255) + chr((n >> 8) & 255))
        elif t == 209:    # MKS$
            self.setStr(self.numToMbf(x, 3))
        elif t == 210:    # MKD$
            self.setStr(self.numToMbf(x, 7))
        else:
            self.synErr()

    # ----- Sauts ----------------------------------------------------------------

    def gotoIdx(self, i):
        if i < 1 or i > len(self.prog):
            self.err(8)
        self.loadLine(i)
        self.currPos = 0
        self.jumped = True
        if self.tron:
            self.outS('[%d]' % self.prog[i - 1][0])

    def jumpTo(self, n):
        found, i = self.findLine(n)
        if not found:
            self.err(8)
        self.gotoIdx(i)

    def doBreak(self, p):
        if 0 < self.currLinePtr <= len(self.prog):
            self.screenMsg('%s%s%d' % (MSG_BREAK, MSG_AT_LINE, self.prog[self.currLinePtr - 1][0]))
            self.contOk = True
            self.contPtr = self.currLinePtr
            self.contPos = p
            self.contJump = True
        else:
            self.screenMsg(MSG_BREAK)
        self.stopExec = True

    # ----- PRINT, PRINT USING et WRITE ------------------------------------------

    @staticmethod
    def fmtNum(x, b, a, fl):
        neg = x < 0
        x = abs(x)
        i = max(0, a)
        w = b + a + 1 + (1 if fl & 2 else 0) + (1 if fl & 97 else 0)
        e = dg = 0
        if fl & 16:
            w += 4
            dg = b
            if not fl & 97:
                dg -= 1
            if x != 0:
                e = int(math.log(x) / math.log(10)) - dg + 1
                m = x / 10.0 ** e
                while m >= 10.0 ** dg:
                    m /= 10
                    e += 1
                while m < 10.0 ** (dg - 1) and dg > 0:
                    m *= 10
                    e -= 1
                m = math.floor(m * 10.0 ** i + 0.5) / 10.0 ** i
                if m >= 10.0 ** dg:
                    m /= 10
                    e += 1
                x = m
        s = '%.*f' % (min(50, i), x)
        if a < 0 and '.' in s:
            s = s[:s.index('.')]
        if (b == 0 or (fl & 16 and dg == 0)) and s[:2] == '0.':
            s = s[1:]
        if fl & 8:
            p = s.find('.')
            d = '' if p < 0 else s[p:]
            s = s if p < 0 else s[:p]
            s = re.sub(r'\B(?=(.{3})+$)', ',', s) + d
        if fl & 16:
            s += 'E' + ('-' if e < 0 else '+') + '%02d' % abs(e)
        if fl & 2:
            s = '$' + s
        d = ''
        if neg:
            d = '-'
        elif fl & 33:
            d = '+'
        elif fl & 64:
            d = ' '
        s = s + d if fl & 96 else d + s
        if len(s) > w:
            return '%' + s
        return rep('*' if fl & 4 else ' ', w - len(s)) + s

    def doUsing(self):
        f = self.evalS()
        if not (self.accept(';') or self.accept(',')):
            self.synErr()
        size = len(f)

        def at(j):
            return f[j] if j < size else '\0'

        def closing(j):
            """Position du « \\ » qui ferme le champ commencé en j."""
            q = j + 1
            while at(q) == ' ':
                q += 1
            return q

        def fieldAt(j):
            """Indique si un champ de format commence à la position j."""
            c = at(j)
            n = at(j + 1)
            if c in ('!', '&', '#'):
                return True
            if c == '\\':
                return at(closing(j)) == '\\'
            if c == '.':
                return n == '#'
            if c == '+':
                return n != '\0' and n in '#.$*'
            if c == '$' or c == '*':
                return n == c
            return False

        if not any(fieldAt(j) for j in range(size)):
            self.err(5)
        p = 0

        def literal(wrap):
            """Affiche le texte littéral jusqu'au champ suivant."""
            nonlocal p
            while True:
                if p >= size:
                    if not wrap:
                        return
                    p = 0
                if fieldAt(p):
                    return
                if at(p) == '_' and p < size - 1:
                    p += 1
                self.outS(at(p))
                p += 1

        noNL = False
        while True:
            literal(True)
            self.evaluate()
            c = at(p)
            if c in ('!', '&', '\\'):
                if self.vt != '$':
                    self.err(13)
                if c == '!':
                    self.outS((self.vs + ' ')[0])
                    p += 1
                elif c == '&':
                    self.outS(self.vs)
                    p += 1
                else:
                    q = closing(p)
                    width = q - p + 1
                    self.outS((self.vs + rep(' ', width))[:width])
                    p = q + 1
            else:
                if self.vt == '$':
                    self.err(13)
                fl = b = 0
                a = -1
                if at(p) == '+':
                    fl = 1
                    p += 1
                if f.startswith('**$', p):
                    fl |= 6
                    b = 2
                    p += 3
                elif f.startswith('**', p):
                    fl |= 4
                    b = 2
                    p += 2
                elif f.startswith('$$', p):
                    fl |= 2
                    b = 1
                    p += 2
                while at(p) == '#' or at(p) == ',':
                    if at(p) == ',':
                        fl |= 8
                    b += 1
                    p += 1
                if at(p) == '.':
                    a = 0
                    p += 1
                    while at(p) == '#':
                        a += 1
                        p += 1
                if f.startswith('^^^^', p):
                    fl |= 16
                    p += 4
                if not fl & 1:
                    if at(p) == '+':
                        fl |= 32
                        p += 1
                    elif at(p) == '-':
                        fl |= 64
                        p += 1
                self.outS(self.fmtNum(self.vn, b, a, fl))
            if self.accept(';') or self.accept(','):
                if self.endOfStmt():
                    noNL = True
                    break
            else:
                if not self.endOfStmt():
                    self.synErr()
                literal(False)
                break
        if not noNL:
            self.outLn()

    def fileTarget(self):
        """Traite le « #n, » facultatif de PRINT et WRITE."""
        self.outF = self.checkFile(self.evalI(), 'O')
        if not self.accept(',') and not self.endOfStmt():
            self.synErr()

    def doPrint(self, dev):
        self.outF = dev
        if dev == 0 and self.accept('#'):
            self.fileTarget()
        if self.acceptTok(kUSING):
            self.doUsing()
            return
        noNL = False
        w = self.outWidth()
        while not self.endOfStmt():
            c = self.nextCh()
            noNL = True
            n = self.tokAt(self.currPos)
            if c == ';':
                self.currPos += 1
            elif c == ',':
                self.currPos += 1
                p = self.outCol()
                if w < 255 and p >= w - w % 14 - 14:
                    self.outLn()
                else:
                    self.outS(rep(' ', 14 - p % 14))
            elif n == kTAB or n == kSPC:
                self.skipTok()
                p = self.evalI()
                self.expect(')')
                p = max(p, 0)
                if n == kTAB and p > 0:
                    p -= 1
                if w < 255:
                    p %= w
                if n == kSPC:
                    self.outS(rep(' ', p))
                else:
                    col = self.outCol()
                    if p > col:
                        self.outS(rep(' ', p - col))
                    elif p < col:
                        self.outLn()
                        self.outS(rep(' ', p))
            else:
                noNL = False
                self.evaluate()
                if self.vt == '$':
                    s = self.vs
                else:
                    s = self.numToStr(self.vn, self.vt)
                    p = self.outCol() + len(s)
                    if (self.nextCh() != ',' or (w < 255 and p >= w - w % 14 - 14) or
                            (p + 1) % 14 != 0):
                        s += ' '
                p = self.outCol()
                if w < 255 and p > 0 and p + len(s) > w:
                    self.outLn()
                self.outS(s)
        if not noNL:
            self.outLn()

    def doWrite(self):
        self.outF = 0
        if self.accept('#'):
            self.fileTarget()
        while not self.endOfStmt():
            self.evaluate()
            if self.vt == '$':
                s = '"' + self.vs + '"'
            else:
                s = self.numToStr(self.vn, self.vt).lstrip(' ')
            self.outS(s)
            if self.accept(',') or self.accept(';'):
                self.outS(',')
            else:
                break
        self.outLn()

    # ----- INPUT, LINE INPUT, DATA, READ et RESTORE -----------------------------

    def fileInput(self, isLine):
        n = self.checkFile(self.evalI(), 'I')
        self.expect(',')
        eol = ('\r', '\n', '\x1a')
        while True:
            r = self.getVarRef()
            if self.fEof(n):
                self.err(62)
            s = []
            c = self.fGet(n)
            if isLine:
                while c not in eol:
                    s.append(c)
                    c = self.fGet(n)
            else:
                while c in (' ', '\r', '\n'):
                    c = self.fGet(n)
                if c == '\x1a':
                    self.err(62)
                if c == '"' and r.t == '$':
                    c = self.fGet(n)
                    while c != '"' and c != '\x1a':
                        s.append(c)
                        c = self.fGet(n)
                    c = self.fGet(n)
                    while c == ' ':
                        c = self.fGet(n)
                else:
                    while c != ',' and c not in eol and (r.t == '$' or c != ' '):
                        s.append(c)
                        c = self.fGet(n)
                    if r.t == '$':
                        s = list(rt(''.join(s)))
                    else:
                        while c == ' ':
                            c = self.fGet(n)
                # Le caractère lu en trop sera relu
                if c != ',' and c not in eol:
                    self.files[n]['look'] = c
            if c == '\r' and self.fPeek(n) == '\n':
                self.fGet(n)
            s = ''.join(s)[:255]
            if r.t == '$':
                self.setStr(s)
            else:
                found, v, t, _ = self.scanNum(s, 0, True)
                self.fix(v if found else 0, t if found else '!')
            self.storeVal(r)
            if isLine or not self.accept(','):
                break

    def doInput(self, isLine):
        if self.accept('#'):
            self.fileInput(isLine)
            return
        self.accept(';')
        prompt = ''
        if self.nextCh() == '"':
            prompt = self.quoted()
            if self.accept(';'):
                if not isLine:
                    prompt += '? '
            elif not self.accept(','):
                self.synErr()
        elif not isLine:
            prompt = '? '
        varPos = self.currPos
        while True:
            self.outF = 0
            self.outS(prompt)
            ln = self.editLine()
            if ln is None:
                self.outLn()
                self.doBreak(self.stmtPos)
                return
            if isLine:
                r = self.getVarRef()
                self.setStr(ln)
                self.storeVal(r)
                return
            # Une première passe vérifie la saisie, la seconde range les valeurs
            if self.parseInput(ln, varPos, False) and self.parseInput(ln, varPos, True):
                return
            self.outS(octets('?Recommencez depuis le début'))
            self.outLn()

    def parseInput(self, ln, varPos, store):
        """Associe la saisie d'un INPUT aux variables. Retourne faux si la
        saisie ne convient pas."""
        self.currPos = varPos
        p = 0
        size = len(ln)
        ok = True
        while ok:
            r = self.getVarRef()
            while p < size and ln[p] == ' ':
                p += 1
            if r.t == '$':
                if p < size and ln[p] == '"':
                    p += 1
                    start = p
                    while p < size and ln[p] != '"':
                        p += 1
                    v = ln[start:p]
                    p += 1
                    while p < size and ln[p] == ' ':
                        p += 1
                else:
                    start = p
                    while p < size and ln[p] != ',':
                        p += 1
                    v = rt(ln[start:p])
                self.setStr(v)
            else:
                self.vn = 0
                self.vt = '!'
                if p < size and ln[p] != ',':
                    try:
                        ok, self.vn, self.vt, p = self.scanNum(ln, p, True)
                    except GwError:
                        ok = False
                while p < size and ln[p] == ' ':
                    p += 1
                if r.t == '%' and (self.vn < -32768 or self.vn > 32767):
                    ok = False
            if not ok:
                break
            if store:
                self.storeVal(r)
            if self.accept(','):
                if p < size and ln[p] == ',':
                    p += 1
                else:
                    ok = False
            else:
                if p < size:
                    ok = False
                break
        return ok

    def nextData(self):
        """Retourne la prochaine donnée d'un DATA, ou None."""
        while self.dataPtr <= len(self.prog):
            num, text = self.prog[self.dataPtr - 1]
            size = len(text)
            p = self.dataPos
            if not self.dataIn:
                while p < size:
                    c = text[p]
                    if c == '"':
                        p += 1
                        while p < size and text[p] != '"':
                            p += 1
                        p += 1
                    elif c == "'" or c == chr(0x80 + kREM):
                        p = size
                    elif c == chr(0x80 + kDATA):
                        self.dataIn = True
                        p += 1
                        break
                    else:
                        p += 2 if c == '\xff' else 1
                if not self.dataIn:
                    self.dataPtr += 1
                    self.dataPos = 0
                    continue
            while p < size and text[p] == ' ':
                p += 1
            if p < size and text[p] == '"':
                p += 1
                q = p
                while p < size and text[p] != '"':
                    p += 1
                v = text[q:p]
                while p < size and text[p] != ',' and text[p] != ':':
                    p += 1
            else:
                q = p
                while p < size and text[p] != ',' and text[p] != ':':
                    p += 1
                v = rt(text[q:p])
            if p < size and text[p] == ',':
                p += 1
            else:
                self.dataIn = False
            self.dataPos = p
            self.dataLine = num
            return v
        return None

    def doRead(self):
        while True:
            r = self.getVarRef()
            v = self.nextData()
            if v is None:
                self.err(4)
            if r.t == '$':
                self.setStr(v)
            else:
                self.vn = 0
                self.vt = '!'
                if v != '':
                    found, x, t, p = self.scanNum(v, 0, True)
                    if not found or p < len(v):
                        self.forceLine = self.dataLine
                        self.synErr()
                    self.vn = x
                    self.vt = t
            self.storeVal(r)
            if not self.accept(','):
                break

    def doRestore(self):
        self.dataPtr = 1
        self.dataPos = 0
        self.dataIn = False
        if self.isDigit():
            found, i = self.findLine(self.parseLineNum())
            if not found:
                self.err(8)
            self.dataPtr = i

    # ----- OPEN, CLOSE, FIELD, GET, PUT, LSET et RSET ---------------------------

    def doOpen(self):
        name = self.evalS()
        m = ' '
        rl = 128
        if self.acceptTok(kFOR):
            if self.acceptTok(kINPUT):
                m = 'I'
            else:
                modes = {'OUTPUT': 'O', 'APPEND': 'A', 'RANDOM': 'R'}
                w = self.readWord()
                if w not in modes:
                    self.synErr()
                m = modes[w]
            if self.readWord() != 'AS':
                self.synErr()
            self.accept('#')
            n = self.evalI()
            if self.acceptTok(kLEN):
                self.expect('=')
                rl = self.evalI()
        else:
            if name != '':
                m = upper(name[0])
            self.expect(',')
            self.accept('#')
            n = self.evalI()
            self.expect(',')
            name = self.evalS()
            if self.accept(','):
                rl = self.evalI()
        if n < 1 or n > MAX_FILE:
            self.err(52)
        if n in self.files:
            self.err(55)
        if rl < 1 or rl > 32767:
            self.err(5)
        if m not in ('I', 'O', 'A', 'R'):
            self.err(54)
        path = to_path(name)
        if m == 'I' or m == 'R':
            path = self.findFile(path)
        h = None
        if path != '' and not os.path.isdir(path):
            try:
                if m == 'R':
                    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0)
                    h = os.fdopen(os.open(path, flags, 0o666), 'r+b')
                else:
                    h = open(path, {'I': 'rb', 'O': 'wb', 'A': 'ab'}[m])
            except (OSError, ValueError):
                h = None
        if h is None:
            self.err(self.ioError(path))
        self.files[n] = {'h': h, 'mode': m, 'col': 0, 'cnt': 0, 'look': None,
                         'len': rl, 'buf': '\0' * rl, 'rec': 0, 'eof': False}

    def doClose(self):
        if self.endOfStmt():
            self.closeAll()
            return
        while True:
            self.accept('#')
            n = self.evalI()
            if n < 1 or n > MAX_FILE:
                self.err(52)
            self.closeFile(n)
            if not self.accept(','):
                break

    def syncFields(self, n):
        for f in self.fields:
            if f['f'] == n:
                f['ref'].set(self.files[n]['buf'][f['ofs']:f['ofs'] + f['len']])

    def doField(self):
        self.accept('#')
        n = self.checkFile(self.evalI(), 'R')
        o = 0
        while self.accept(','):
            w = self.evalB()
            if self.readWord() != 'AS':
                self.synErr()
            r = self.getVarRef()
            if r.t != '$':
                self.err(13)
            if o + w > self.files[n]['len']:
                self.err(50)
            self.dropFields(0, r.id())
            self.fields.append({'f': n, 'ofs': o, 'len': w, 'ref': r})
            o += w
        self.syncFields(n)

    def doFileGetPut(self, isPut):
        self.accept('#')
        n = self.checkFile(self.evalI(), 'R')
        rec = self.files[n]['rec'] + 1
        if self.accept(','):
            rec = math.floor(self.evalN())
        if rec < 1 or rec > 16777215:
            self.err(63)
        f = self.files[n]
        f['h'].seek((int(rec) - 1) * f['len'])
        if isPut:
            self.fWrite(f, f['buf'])
            f['h'].flush()
        else:
            s = f['h'].read(f['len']).decode('latin-1')
            f['eof'] = len(s) < f['len']
            f['buf'] = s.ljust(f['len'], '\0')
            self.syncFields(n)
        f['rec'] = int(rec)

    def doLRSet(self, isR):
        r = self.getVarRef()
        if r.t != '$':
            self.err(13)
        self.expect('=')
        v = self.evalS()
        field = None
        for f in self.fields:
            if f['ref'].id() == r.id():
                field = f
        size = field['len'] if field else len(r.get())
        v = v[:size]
        s = v.rjust(size) if isR else v.ljust(size)
        if field:
            f = self.files[field['f']]
            f['buf'] = f['buf'][:field['ofs']] + s + f['buf'][field['ofs'] + size:]
        r.set(s)

    # ----- BSAVE, BLOAD, CALL, PALETTE et WAIT ----------------------------------

    def doBSaveLoad(self, isLoad):
        path = to_path(self.evalS())
        seg = self.defSeg
        o = size = 0
        hasO = self.accept(',')
        if hasO:
            o = word(self.evalN())
        if not isLoad:
            self.expect(',')
            size = word(self.evalN())
        if isLoad:
            path = self.findFile(path)
            data = read_file(path) if os.path.isfile(path) else None
            if data is None:
                self.err(self.ioError(path))
            if len(data) < 7 or data[0] != '\xfd':
                self.err(54)
            _, fo, fl = struct.unpack('<HHH', data[1:7].encode('latin-1'))
            if not hasO:
                o = fo
            for i in range(min(fl, len(data) - 7)):
                self.pokeB(o + i, ord(data[7 + i]))
        else:
            data = '\xfd' + struct.pack('<HHH', seg, o, size).decode('latin-1')
            data += ''.join(chr(self.peekB(o + i)) for i in range(size))
            if not write_file(path, data):
                self.err(self.ioError(path))

    def doCall(self):
        if self.nextCh() not in ALPHA:
            self.synErr()
        k = self.readName()
        if k in self.vars.d and k[-1] == '$':
            self.err(13)
        if self.accept('('):
            while True:
                self.getVarRef()
                if not self.accept(','):
                    break
            self.expect(')')
        self.err(5)  # Pas de langage machine

    def arrRef(self):
        """Référence à un tableau (nom seul ou élément de départ)."""
        self.nextCh()
        p = self.currPos
        if self.cur() not in ALPHA:
            self.synErr()
        k = self.readName()
        o = 0
        c = self.cur()
        if c == '(' or c == '[':
            self.currPos = p
            r = self.getVarRef()
            o = r.k * self.SIZES[r.t]
        if k not in self.arrays:
            self.err(5)
        return self.arrays[k], o

    def setPal(self, a, c):
        if self.inGraph:
            self.palette[self.gColor(a) & 15] = c
            self.gDirty = True

    def doPalette(self):
        if self.endOfStmt():
            self.resetPalette()
            self.gDirty = True
            return
        if self.acceptTok(kUSING):
            a, o = self.arrRef()
            if a.type != '%':
                self.err(13)
            if o + 32 > a.count * 2:
                self.err(5)
            for i in range(16):
                c = self.getInt(a, o + i * 2)
                if 0 <= c <= 63:
                    self.setPal(i, c)
            return
        a = self.evalI()
        self.expect(',')
        c = self.evalI()
        if a < 0 or a > 15 or c < -1 or c > 63:
            self.err(5)
        if c >= 0:
            self.setPal(a, c)

    def doWait(self):
        self.evalN()
        self.expect(',')
        self.evalB()
        if self.accept(','):
            self.evalB()

    # ----- Affectations et déclarations -----------------------------------------

    def doLet(self):
        r = self.getVarRef()
        self.expect('=')
        self.evaluate()
        self.storeVal(r)

    def doMidStmt(self):
        self.expect('(')
        r = self.getVarRef()
        if r.t != '$':
            self.err(13)
        self.expect(',')
        n = self.evalB()
        m = 255
        if self.accept(','):
            m = self.evalB()
        self.expect(')')
        self.expect('=')
        s = self.evalS()
        v = r.get()
        if n == 0 or n > len(v):
            self.err(5)
        m = min(m, len(s), len(v) - n + 1)
        r.set(v[:n - 1] + s[:m] + v[n - 1 + m:])

    def doDim(self):
        while True:
            if self.nextCh() not in ALPHA:
                self.synErr()
            k = self.readName()
            if not (self.accept('(') or self.accept('[')):
                self.synErr()
            d = []
            while True:
                if len(d) >= MAX_DIM:
                    self.err(9)
                d.append(self.evalI())
                if not self.accept(','):
                    break
            if not (self.accept(')') or self.accept(']')):
                self.synErr()
            if k in self.arrays:
                self.err(10)
            self.makeArr(k, d)
            if not self.accept(','):
                break

    def doErase(self):
        while True:
            if self.nextCh() not in ALPHA:
                self.synErr()
            k = self.readName()
            if self.accept('('):
                self.expect(')')
            if k not in self.arrays:
                self.err(5)
            del self.arrays[k]
            if not self.accept(','):
                break

    def doOption(self):
        if self.readWord() != 'BASE':
            self.synErr()
        n = self.parseLineNum()
        if n > 1:
            self.synErr()
        if self.arrays:
            self.err(10)
        self.optBase = n

    def doDef(self):
        if self.acceptTok(kFN):
            if self.currLinePtr == 0:
                self.err(12)
            if self.nextCh() not in ALPHA:
                self.synErr()
            k = self.readName()
            self.fns[k] = (self.currLinePtr, self.currPos)
            self.skipStmt()
        elif self.acceptTok(kUSR):
            n = 0
            if self.cur() in DIGITS:
                n = int(self.cur())
                self.currPos += 1
            self.expect('=')
            self.evalN()
            self.usrDef |= 1 << n
        else:
            if self.readWord() != 'SEG':
                self.synErr()
            self.defSeg = 0
            if self.accept('='):
                self.defSeg = word(self.evalN())

    def doDefType(self, t):
        types = {44: '$', 45: '%', 46: '!', 47: '#'}
        while True:
            d = self.nextCh()
            if d not in ALPHA:
                self.synErr()
            self.currPos += 1
            e = d
            if self.accept('-'):
                e = self.nextCh()
                if e not in ALPHA:
                    self.synErr()
                self.currPos += 1
            for c in range(ord(d), ord(e) + 1):
                self.defT[chr(c)] = types[t]
            if not self.accept(','):
                break

    def doSwap(self):
        a = self.getVarRef()
        self.expect(',')
        b = self.getVarRef()
        if a.t != b.t:
            self.err(13)
        v = a.get()
        a.set(b.get())
        b.set(v)

    # ----- Boucles, sous-programmes et conditions --------------------------------

    def scanTo(self, opening, closing):
        """Recherche du NEXT (ou WEND) correspondant, en sautant les blocs
        imbriqués."""
        depth = 0
        while True:
            if self.currPos >= len(self.currLine):
                if self.currLinePtr == 0 or self.currLinePtr >= len(self.prog):
                    return False
                self.loadLine(self.currLinePtr + 1)
                self.currPos = 0
                continue
            c = self.currLine[self.currPos]
            if c == '"':
                self.skipString()
                continue
            if c == "'":
                self.skipLine()
                continue
            t = self.tokAt(self.currPos)
            if t > 0:
                self.skipTok()
            else:
                self.currPos += 1
            if t == kREM:
                self.skipLine()
            elif t == kDATA:
                self.skipData()
            elif t == opening:
                depth += 1
            elif t == closing:
                if closing == kNEXT:
                    while True:
                        if self.nextCh() in ALPHA:
                            while self.cur() in NAME_CHARS:
                                self.currPos += 1
                            if self.cur() in ('%', '!', '#', '$'):
                                self.currPos += 1
                        if depth == 0:
                            return True
                        depth -= 1
                        if not self.accept(','):
                            break
                else:
                    if depth == 0:
                        return True
                    depth -= 1

    def doNext(self):
        while True:
            i = len(self.forStk)
            if i == 0:
                self.err(1)
            if not self.endOfStmt():
                ident = self.getVarRef().id()
                while i > 0 and self.forStk[i - 1]['id'] != ident:
                    i -= 1
                if i == 0:
                    self.err(1)
            del self.forStk[i:]
            f = self.forStk[i - 1]
            ref = f['ref']
            step = f['stp']
            self.storeNum(ref, ref.get() + step)
            v = ref.get()
            if (step >= 0 and v <= f['lim']) or (step < 0 and v >= f['lim']):
                self.loadLine(f['lp'])
                self.currPos = f['pos']
                return
            self.forStk.pop()
            if not self.accept(','):
                break

    def doFor(self):
        r = self.getVarRef()
        if r.t == '$':
            self.err(13)
        self.expect('=')
        x = self.evalN()
        self.expectTok(kTO)
        lim = self.evalN()
        step = 1
        if self.acceptTok(kSTEP):
            step = self.evalN()
        if not self.endOfStmt():
            self.synErr()
        if r.t == '%':
            lim = self.cint(lim)
            step = self.cint(step)
        elif r.t == '!':
            lim = sng(lim)
            step = sng(step)
        self.storeNum(r, x)
        ident = r.id()
        for i in range(len(self.forStk) - 1, -1, -1):
            if self.forStk[i]['id'] == ident:
                del self.forStk[i:]
                break
        if len(self.forStk) >= MAX_FOR:
            self.err(7)
        self.forStk.append({'ref': r, 'id': ident, 'lim': lim, 'stp': step,
                            'lp': self.currLinePtr, 'pos': self.currPos})
        v = r.get()
        if (step >= 0 and v > lim) or (step < 0 and v < lim):
            self.forStk.pop()
            if not self.scanTo(kFOR, kNEXT):
                self.err(26)
            if self.accept(','):
                self.doNext()

    def doWhile(self):
        p = self.stmtPos
        v = self.evalN()
        here = (self.currLinePtr, p)
        top = bool(self.whileStk) and self.whileStk[-1] == here
        if v != 0:
            if not top:
                if len(self.whileStk) >= MAX_WHILE:
                    self.err(7)
                self.whileStk.append(here)
        else:
            if top:
                self.whileStk.pop()
            if not self.scanTo(kWHILE, kWEND):
                self.err(29)

    def doWend(self):
        if not self.whileStk:
            self.err(30)
        line, pos = self.whileStk[-1]
        self.loadLine(line)
        self.currPos = pos
        self.jumped = True

    def gosubFrame(self, jmp, ev):
        return {'lp': self.currLinePtr, 'pos': self.currPos, 'for': len(self.forStk),
                'while': len(self.whileStk), 'jmp': jmp, 'ev': ev}

    def pushGosub(self, n):
        if len(self.gosubStk) >= MAX_GOSUB:
            self.err(7)
        frame = self.gosubFrame(False, 0)
        self.jumpTo(n)
        self.gosubStk.append(frame)

    def doReturn(self):
        if not self.gosubStk:
            self.err(3)
        g = self.gosubStk.pop()
        del self.forStk[g['for']:]
        del self.whileStk[g['while']:]
        if g['ev'] > 0 and self.evSt.get(g['ev']) == 2:
            self.evSt[g['ev']] = 1
        if self.isDigit():
            self.jumpTo(self.parseLineNum())
        else:
            self.loadLine(g['lp'])
            self.currPos = g['pos']
            self.jumped = g['jmp']

    # Interception des événements : KEY(n), TIMER, COM(n), PEN, PLAY, STRIG(n)
    def evParse(self, t, isOn):
        x = 0
        if t != kPEN and (isOn or (t != kTIMER and t != kPLAY)):
            self.expect('(')
            x = self.evalN()
            self.expect(')')
        n = round_i(x)
        if t == kKEY:
            if n < 1 or n > 20:
                self.err(5)
            return n
        if t == kTIMER:
            if isOn:
                if x <= 0 or x > 86400:
                    self.err(5)
                self.timerInt = x
            return 21
        if t == kCOM:
            if n < 1 or n > 2:
                self.err(5)
            return 21 + n
        if t == kPEN:
            return 24
        if t == kPLAY:
            return 25
        if n < 0 or n > 6 or n & 1:
            self.err(5)
        return 26 + n // 2

    def doEvSet(self, i):
        if self.acceptTok(kON):
            self.evSt[i] = 1
            if i == 21:
                self.timerRef = self.secs()
            if i <= 14:
                self.rawMode(True)
        elif self.acceptTok(kOFF):
            self.evSt[i] = 0
            self.evPend[i] = False
        elif self.acceptTok(kSTOP):
            self.evSt[i] = 2
        else:
            self.synErr()

    def fireEvent(self):
        """Déclenche un événement en attente : GOSUB implicite."""
        if self.evSt.get(21) == 1:
            s = self.secs() - self.timerRef
            if s < 0:
                s += 86400
            if s >= self.timerInt:
                self.evPend[21] = True
                self.timerRef = self.secs()
        for i in sorted(self.evPend):
            if not self.evPend[i] or self.evSt.get(i) != 1 or not self.evLine.get(i):
                continue
            self.evPend[i] = False
            found, j = self.findLine(self.evLine[i])
            if len(self.gosubStk) < MAX_GOSUB and found:
                self.gosubStk.append(self.gosubFrame(True, i))
                self.evSt[i] = 2
                self.gotoIdx(j)
            return

    def doOn(self):
        t = self.peekTok()
        if t in (kKEY, kTIMER, kCOM, kPEN, kPLAY, kSTRIG):
            self.skipTok()
            n = self.evParse(t, True)
            self.expectTok(kGOSUB)
            line = self.parseLineNum()
            if line != 0 and not self.findLine(line)[0]:
                self.err(8)
            self.evLine[n] = line
            return
        if self.acceptTok(kERROR):
            self.expectTok(kGOTO)
            line = self.parseLineNum()
            if line == 0:
                self.onErrLine = 0
                if self.inHandler:
                    self.forceLine = self.errLin
                    self.err(self.errNum)
            else:
                if not self.findLine(line)[0]:
                    self.err(8)
                self.onErrLine = line
            return
        n = self.evalI()
        if n < 0 or n > 255:
            self.err(5)
        isSub = False
        if self.acceptTok(kGOSUB):
            isSub = True
        elif not self.acceptTok(kGOTO):
            self.synErr()
        lines = []
        while True:
            lines.append(self.parseLineNum())
            if not self.accept(','):
                break
        if n == 0 or n > len(lines):
            return
        if isSub:
            self.pushGosub(lines[n - 1])
        else:
            self.jumpTo(lines[n - 1])

    def doIf(self):
        self.evaluate()
        if self.vt == '$':
            self.err(13)
        cond = self.vn != 0
        self.accept(',')
        isGoto = self.acceptTok(kGOTO)
        if not isGoto and not self.acceptTok(kTHEN):
            self.synErr()
        if not cond:
            # Recherche du ELSE correspondant en tenant compte des IF imbriqués
            isGoto = False
            depth = 0
            while True:
                if self.currPos >= len(self.currLine):
                    return
                c = self.currLine[self.currPos]
                if c == '"':
                    self.skipString()
                elif c == "'":
                    self.skipLine()
                else:
                    t = self.tokAt(self.currPos)
                    if t > 0:
                        self.skipTok()
                    else:
                        self.currPos += 1
                    if t == kREM:
                        self.skipLine()
                    elif t == kDATA:
                        self.skipData()
                    elif t == kIF:
                        depth += 1
                    elif t == kELSE:
                        if depth == 0:
                            break
                        depth -= 1
        if self.isDigit():
            self.jumpTo(self.parseLineNum())
        elif isGoto:
            self.synErr()
        else:
            self.jumped = True

    # ----- Programme : effacement, chargement, sauvegarde ------------------------

    def resetRun(self):
        self.forStk = []
        self.gosubStk = []
        self.whileStk = []
        self.dataPtr = 1
        self.dataPos = 0
        self.dataIn = False

    def clearVars(self):
        self.fields = []
        self.vars = Store()
        self.arrays = {}
        self.fns = {}
        self.varPtrs = {}
        self.ptrKeys = {}

    def clearAll(self):
        self.clearVars()
        self.defT = {}
        self.optBase = 0
        self.resetRun()
        self.rndX = 0x4FC752
        self.onErrLine = 0
        self.inHandler = False
        self.contOk = False
        self.closeAll()
        self.evSt = {}
        self.evPend = {}
        self.evLine = {}
        self.commonStr = ','

    @staticmethod
    def addExt(s):
        return s if re.search(r'\.[^.\\/:]*\Z', s) else s + '.BAS'

    def loadBinary(self, data):
        """Charge un programme enregistré en format binaire (en jetons)."""
        pos = 1  # Saute la signature FF
        size = len(data)
        pend = -1
        eof = False

        def rb():
            nonlocal pos, pend, eof
            if pend >= 0:
                b, pend = pend, -1
                return b
            if pos >= size:
                eof = True
                return 0
            pos += 1
            return ord(data[pos - 1])

        def rw():
            low = rb()
            return low + rb() * 256

        def num(t, k):
            buf = ''.join(chr(rb()) for _ in range(k))
            x = self.mbfToNum(buf, k - 1)
            s = self.numToStr(x, t).lstrip(' ')
            if t == '#' and 'D' not in s and len(s) <= 8:
                s += '#'
            elif t == '!' and '.' not in s and 'E' not in s and abs(x) <= 32767:
                s += '!'
            return s

        signs = '>=<+-*/^'
        while True:
            if rw() == 0:
                break
            n = rw()
            s = ''
            lit = inQ = dataM = False
            while True:
                b = rb()
                if b == 0 or eof:
                    break
                if lit or (inQ and b != 0x22):
                    s += chr(b)
                elif b == 0x22:
                    inQ = not inQ
                    s += '"'
                elif dataM:
                    s += chr(b)
                    if b == 0x3A:
                        dataM = False
                elif b == 0x0B:
                    s += '&O%o' % rw()
                elif b == 0x0C:
                    s += '&H%X' % rw()
                elif b == 0x0D or b == 0x0E:
                    s += str(rw())
                elif b == 0x0F:
                    s += str(rb())
                elif 0x11 <= b <= 0x1B:
                    s += str(b - 0x11)
                elif b == 0x1C:
                    s += str(signed16(rw()))
                elif b == 0x1D:
                    s += num('!', 4)
                elif b == 0x1F:
                    s += num('#', 8)
                elif b == 0x3A:
                    b2 = rb()
                    if b2 == 0xA1:
                        s += tok_str(kELSE)
                    elif b2 == 0x8F:
                        # « :REM' » est la forme en jetons de l'apostrophe ; un
                        # « :REM » ordinaire doit conserver son deux-points
                        b3 = rb()
                        s += "'" if b3 == 0xD9 else ':' + tok_str(kREM)
                        if b3 != 0xD9:
                            pend = b3
                        lit = True
                    else:
                        s += ':'
                        pend = b2
                elif b == 0x8F:
                    b2 = rb()
                    if b2 == 0xD9:
                        s += "'"
                    else:
                        s += tok_str(kREM)
                        pend = b2
                    lit = True
                elif b == 0x84:
                    s += tok_str(kDATA)
                    dataM = True
                elif 0xE6 <= b <= 0xED:
                    s += signs[b - 0xE6]
                elif b == 0xF4:
                    s += '\\'
                elif b == 0xD9:
                    s += "'"
                elif b >= 0xFD:
                    b2 = rb() - 0x81 + {0xFD: 205, 0xFE: 165, 0xFF: 128}[b]
                    if 128 <= b2 <= 215:
                        s += tok_str(b2)
                else:
                    s += chr(b)
            self.storeLine(n, s[:255])
            if eof:
                break

    def loadProgram(self, name, merge):
        name = self.addExt(name)
        path = self.findFile(to_path(name))
        data = read_file(path) if os.path.isfile(path) else None
        if data is None:
            self.err(self.ioError(path))
        first = data[:1]
        if not merge:
            self.prog = []
        if first == '\xff':
            if merge:
                self.err(54)
            self.loadBinary(data)
        else:
            if first == '\xfe':
                self.err(54)  # Fichier protégé
            data = data.split('\x1a', 1)[0]
            if data.startswith('\xef\xbb\xbf'):  # Marque d'ordre des octets UTF-8
                data = data[3:]
            for s in re.split(r'\r\n|\r|\n', data):
                s = lt(s[:255])
                if s == '':
                    continue
                if s[0] not in DIGITS:
                    self.err(66)
                p = span(s, 0, DIGITS)
                n = int(s[:min(p, 7)])
                if n > 65529:
                    self.synErr()
                self.storeLine(n, self.crunch(lt(s[p:])))
        self.fileName = name

    def doSave(self):
        name = self.fileName
        if self.moreArg():
            name = self.evalS()
        if self.accept(','):
            self.readWord()
        if name == '':
            self.err(64)
        name = self.addExt(name)
        out = ''.join('%d %s%s' % (n, self.detok(text), os.linesep) for n, text in self.prog)
        path = to_path(name)
        if os.path.isdir(path) or not write_file(path, out):
            self.err(self.ioError(path))
        self.fileName = name

    def parseRange(self):
        a = 0
        b = 65535
        if self.isDigit():
            a = b = self.parseLineNum()
            if self.accept('-'):
                b = 65535
                if self.isDigit():
                    b = self.parseLineNum()
        elif self.accept('-'):
            b = self.parseLineNum()
        return a, b

    def doList(self, dev):
        a, b = self.parseRange()
        self.outF = dev
        for n, text in self.prog:
            if n < a or n > b:
                continue
            self.outS('%d ' % n)
            self.outS(self.detok(text))
            self.outLn()
            if self.breakFlag:
                self.breakFlag = False
                break
        self.outF = 0
        self.stopExec = True

    def deleteRange(self, a, b):
        n = len(self.prog)
        self.prog = [line for line in self.prog if line[0] < a or line[0] > b]
        return n - len(self.prog)

    def doDelete(self):
        a, b = self.parseRange()
        if self.deleteRange(a, b) == 0:
            self.err(5)
        self.clearAll()
        self.stopExec = True

    def doRenum(self):
        new = 10
        old = 0
        step = 10
        if self.isDigit():
            new = self.parseLineNum()
        if self.accept(','):
            if self.isDigit():
                old = self.parseLineNum()
            if self.accept(','):
                step = self.parseLineNum()
        count = len(self.prog)
        i0 = self.findLine(old)[1]
        if (step == 0 or (1 < i0 <= count and self.prog[i0 - 2][0] >= new) or
                new + (count - i0) * step > 65529):
            self.err(5)
        refs = (kGOTO, kGOSUB, kTHEN, kELSE, kRESTORE, kRESUME, kRUN)
        texts = []
        for num, s in self.prog:
            p = 0
            while p < len(s):
                c = s[p]
                if c == '"':
                    p += 1
                    while p < len(s) and s[p] != '"':
                        p += 1
                    p += 1
                    continue
                if c == "'" or c == chr(0x80 + kREM) or c == chr(0x80 + kDATA):
                    break
                if c == '\xff':
                    t = ord(s[p + 1]) if p + 1 < len(s) else 0
                    p += 2
                else:
                    t = ord(c) - 0x80
                    p += 1
                if t not in refs:
                    continue
                while True:
                    p += span(s, p, ' ')
                    if p >= len(s) or s[p] not in DIGITS:
                        break
                    q = p
                    p += span(s, p, DIGITS)
                    n = int(s[q:q + min(7, p - q)])
                    found, j = self.findLine(n)
                    if n <= 65529 and found:
                        if j >= i0:
                            u = str(new + (j - i0) * step)
                            s = s[:q] + u + s[p:]
                            p = q + len(u)
                    else:
                        self.screenMsg('Ligne %d %s%s%d' % (n, octets('indéfinie'), MSG_AT_LINE, num))
                    p += span(s, p, ' ')
                    if p >= len(s) or s[p] != ',':
                        break
                    p += 1
            texts.append(s)
        for i, s in enumerate(texts):
            self.prog[i][1] = s
        for i in range(i0, count + 1):
            self.prog[i - 1][0] = new + (i - i0) * step
        self.clearAll()
        self.stopExec = True

    # ----- Commandes du système de fichiers --------------------------------------

    @staticmethod
    def matchFiles(pattern):
        """Fichiers correspondant à un nom DOS avec jokers."""
        pattern = pattern.replace('\\', '/')
        if os.path.isdir(pattern):
            pattern = pattern.rstrip('/') + '/*'
        p = pattern.rfind('/')
        if p < 0:
            folder, mask = '.', pattern
        else:
            folder, mask = pattern[:p] or '/', pattern[p + 1:]
        if mask == '*.*':
            mask = '*'
        regex = ''.join('.*' if c == '*' else '.' if c == '?' else re.escape(c) for c in mask)
        regex = re.compile(regex, re.IGNORECASE)
        found = []
        try:
            names = sorted(os.listdir(folder), key=os.fsencode)
        except (OSError, ValueError):
            return found
        for n in names:
            if regex.fullmatch(n):
                found.append((n, n if p < 0 else folder.rstrip('/') + '/' + n))
        return found

    def doFiles(self):
        pattern = '*.*'
        if not self.endOfStmt():
            pattern = self.evalS()
        found = self.matchFiles(to_path(pattern))
        if not found:
            self.err(53)
        self.outF = 0
        self.outS(from_os(os.getcwd()))
        self.outLn()
        for name, path in found:
            n = from_os(name)
            i = n.find('.')
            if 0 < i <= 8 and len(n) - i - 1 <= 3:
                n = n[:i].ljust(8) + n[i:]
            elif i < 0 and len(n) <= 8:
                n = n.ljust(8)
            n = n.ljust(12)
            if os.path.isdir(path):
                n += '<DIR>'
            n = n.ljust(18) + ' '
            if self.outCol() + len(n) > self.scrW:
                self.outLn()
            self.outS(n)
        if self.outCol() > 0:
            self.outLn()
        self.outS('%d octets libres' % shutil.disk_usage('.').free)
        self.outLn()

    def doKill(self):
        found = [path for _, path in self.matchFiles(to_path(self.evalS()))
                 if not os.path.isdir(path)]
        if not found:
            self.err(53)
        for path in found:
            try:
                os.unlink(path)
            except OSError:
                self.err(70)

    def doName(self):
        old = to_path(self.evalS())
        if self.readWord() != 'AS':
            self.synErr()
        new = to_path(self.evalS())
        old = self.findFile(old)
        if not os.path.exists(old):
            self.err(53)
        if os.path.exists(new):
            self.err(58)
        try:
            os.rename(old, new)
        except (OSError, ValueError):
            self.err(self.ioError(new))

    def doDir(self, t):
        d = to_path(self.evalS())
        try:
            if t == kCHDIR:
                os.chdir(d)
            elif t == kMKDIR:
                os.mkdir(d)
            else:
                os.rmdir(d)
        except (OSError, ValueError):
            self.err(76 if t == kCHDIR else 75)

    def doShell(self):
        """Instruction SHELL : lance le shell du système à la demande du
        programme BASIC."""
        c = ''
        if not self.endOfStmt():
            c = to_path(self.evalS())
        self.rawMode(False)
        self.flush()
        if c == '':
            c = os.environ.get('COMSPEC', 'cmd.exe') if os.name == 'nt' else '/bin/sh'
        try:
            subprocess.call(c, shell=True)
        except (OSError, ValueError):
            self.err(5)

    def doSetDateTime(self, t):
        """L'horloge n'est pas modifiée : la valeur est seulement vérifiée."""
        self.expect('=')
        s = self.evalS()
        m = re.match(r'([0-9]*)[-/:]?([0-9]*)[-/:]?([0-9]*)', s)
        a, b, c = [int(v or 0) for v in m.groups()]
        if t == kDATE:
            if a < 1 or a > 12 or b < 1 or b > 31:
                self.err(5)
        elif a > 23 or b > 59 or c > 59:
            self.err(5)

    def doRandomize(self):
        if self.endOfStmt():
            while True:
                self.outF = 0
                self.outS(octets('Germe du générateur aléatoire (-32768 à 32767)? '))
                s = self.editLine()
                if s is None:
                    self.outLn()
                    self.doBreak(self.stmtPos)
                    return
                found, x, _, p = self.scanNum(s, 0, True)
                if found and s[p:].strip(' \t\r\n') == '' and -32768 <= x <= 32767:
                    break
        else:
            x = self.evalN()
        self.rndX = (self.rndX & 0xFF) | ((round_i(x) & 0xFFFF) << 8)
        self.doRnd(1)

    # ----- Écran et clavier ------------------------------------------------------

    def doCls(self):
        if not self.endOfStmt():
            self.evalI()
        if self.inGraph:
            if self.viewOn:
                x1, y1, x2, y2 = self.viewRect()
                self.bar(0, 0, x2 - x1, y2 - y1, 0)
            else:
                self.pix = {}
            self.gText = {}
            self.gCol = self.gRow = 0
            self.gDirty = True
            self.ansi('2J')
            return
        self.clearScreen()
        if self.keyFunction:
            self.showFunctionKey()

    @staticmethod
    def ansiColor(c, base):
        """Séquence ANSI d'une couleur DOS."""
        return base + (0, 4, 2, 6, 1, 5, 3, 7)[c & 7] + (60 if c & 8 else 0)

    def doColor(self):
        f = b = -1
        if self.moreArg():
            f = self.evalI()
        if self.accept(','):
            if self.moreArg():
                b = self.evalI()
            if self.accept(','):
                self.evalI()
        if f > 31 or b > 15:
            self.err(5)
        if self.inGraph:
            if self.gMode == 1:
                if f >= 0:
                    self.gBack = f & 15
            else:
                if f >= 0:
                    self.gFore = self.gColor(f)
                if b >= 0:
                    self.gBack = b
            self.gDirty = True
            return
        if f >= 0:
            self.ansi('%s;%dm' % ('5' if f > 15 else '25', self.ansiColor(f & 15, 30)))
        if b >= 0:
            self.ansi('%dm' % self.ansiColor(b & 7, 40))

    def doLocate(self):
        graph = self.graphText()
        r = self.gRow + 1 if graph else self.row
        c = (self.gCol if graph else self.col) + 1
        if self.moreArg():
            r = self.evalI()
        if self.accept(','):
            if self.moreArg():
                c = self.evalI()
            while self.accept(','):
                if self.moreArg():
                    self.evalI()
        if graph:
            if r < 1 or r > 24 or c < 1 or c > self.scrW:
                self.err(5)
            self.gRow = r - 1
            self.gCol = c - 1
            return
        if r < self.vTop or r > self.vBot or c < 1 or c > self.scrW:
            self.err(5)
        if self.ttyOut:
            self.emit('\033[%d;%dH' % (r, c))
        else:
            # Sortie redirigée : on approche la position avec des espaces
            if r != self.row or c - 1 < self.col:
                self.emit('\n')
                self.col = 0
            self.emit(' ' * (c - 1 - self.col))
        self.row = r
        self.col = c - 1

    def doKey(self):
        if self.nextCh() == '(':
            self.doEvSet(self.evParse(kKEY, False))
        elif self.acceptTok(kON):
            self.keyFunction = True
            self.showFunctionKey()
        elif self.acceptTok(kOFF):
            self.keyFunction = False
            self.showFunctionKey()
        elif self.acceptTok(kLIST):
            for n in range(1, 11):
                self.outS('F%d %s' % (n, self.keyList[n].replace('\r', '')))
                self.outLn()
        else:
            n = self.evalI()
            self.expect(',')
            s = self.evalS()
            if n < 1 or n > 10:
                self.err(5)
            self.keyList[n] = s[:15]
            if self.keyFunction:
                self.showFunctionKey()

    def doWidth(self):
        if self.nextCh() == '"' or self.nextCh() == '#':
            self.skipStmt()
            return
        n = self.evalI()
        if self.accept(','):
            self.evalI()
        if n != 40 and n != 80:
            self.err(5)
        self.scrW = n
        self.vTop = 1
        self.vBot = 24
        self.clearScreen()

    # ----- Son (sans carte son : seules les durées sont respectées) --------------

    def pause(self, seconds):
        """Attente qui peut être interrompue par Ctrl+C."""
        self.flush()
        end = time.time() + seconds
        while not self.breakFlag:
            left = end - time.time()
            if left <= 0:
                break
            time.sleep(min(left, 0.05))

    def delay(self, ms):
        if self.ttyOut and ms > 0:
            self.pause(min(ms, 3600000) / 1000)

    def doSound(self):
        f = self.evalN()
        self.expect(',')
        d = self.evalN()
        if (f < 37 and f != 0) or f > 32767 or d < 0 or d > 65535:
            self.err(5)
        self.delay(d * 1000 / 18.2)

    def playStr(self, s, depth):
        if depth > 8:
            self.err(7)
        ofs = {'A': 9, 'B': 11, 'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7}
        i = 0
        size = len(s)

        def num(default):
            nonlocal i
            while i < size and s[i] == ' ':
                i += 1
            if i < size and s[i] == '=':
                v, i = self.subNum(s, i + 1)
                return v
            if i >= size or s[i] not in DIGITS:
                return default
            v = 0
            while i < size and s[i] in DIGITS:
                if v < 1000:
                    v = v * 10 + int(s[i])
                i += 1
            return v

        while i < size:
            c = upper(s[i])
            i += 1
            n = -2
            length = 0
            if c in ofs:
                n = self.pOct * 12 + ofs[c]
                if i < size and s[i] in '#+-':
                    n += -1 if s[i] == '-' else 1
                    i += 1
                length = num(self.pLen)
            elif c == 'N':
                n = num(0) - 1
                length = self.pLen
            elif c == 'P' or c == 'R':
                n = -1
                length = num(self.pLen)
            elif c == 'O':
                self.pOct = tmod(num(4), 7)
            elif c == '>':
                if self.pOct < 6:
                    self.pOct += 1
            elif c == '<':
                if self.pOct > 0:
                    self.pOct -= 1
            elif c == 'L':
                self.pLen = num(4)
            elif c == 'T':
                self.pTempo = num(120)
            elif c == 'X':
                r, i = self.subRef(s, i)
                if r and r.t == '$':
                    self.playStr(r.get(), depth + 1)
            elif c == 'M':
                if i < size:
                    styles = {'N': 7, 'L': 8, 'S': 6}
                    self.pStyle = styles.get(upper(s[i]), self.pStyle)
                    i += 1
            if self.pLen < 1 or self.pLen > 64 or self.pTempo < 32 or self.pTempo > 255:
                self.pLen = 4
                self.pTempo = 120
                self.err(5)
            if n > -2:
                if length < 1 or length > 64:
                    length = self.pLen
                d = 240000.0 / (self.pTempo * length)
                while i < size and s[i] == '.':
                    d *= 1.5
                    i += 1
                self.delay(d)

    # ----- Graphiques -------------------------------------------------------------

    def needGraph(self):
        if not self.inGraph:
            self.err(5)

    def pair(self):
        self.expect('(')
        a = self.evalN()
        self.expect(',')
        b = self.evalN()
        self.expect(')')
        return a, b

    def parseXY(self):
        rel = self.acceptTok(kSTEP)
        a, b = self.pair()
        if rel:
            a += self.unX(self.glx)
            b += self.unY(self.gly)
        return self.mapX(a), self.mapY(b)

    def optColor(self):
        if self.moreArg():
            return self.gColor(self.evalI())
        return self.gFore

    def doScreen(self):
        m = 0
        if self.nextCh() != ',':
            m = self.evalI()
        while self.accept(','):
            if self.moreArg():
                self.evalI()
        if m == 0:
            if self.inGraph:
                self.renderGraph()
                self.inGraph = False
                self.scrW = 80
                self.vTop = 1
                self.vBot = 24
                self.clearScreen()
                if self.keyFunction:
                    self.showFunctionKey()
            return
        if m not in (1, 2, 7, 8, 9):
            self.err(5)
        if not self.inGraph:
            self.ansi('2J')
        self.inGraph = True
        self.viewOn = self.winOn = False
        self.vox = self.voy = 0
        self.gMode = m
        self.gw = 320 if m in (1, 7) else 640
        self.gh = 350 if m == 9 else 200
        self.gFore = 15
        if m == 1:
            self.gFore = self.gColor(3)
        self.gBack = 0
        self.scrW = self.gw // 8
        self.glx = self.gw // 2
        self.gly = self.gh // 2
        self.gCol = self.gRow = 0
        self.pix = {}
        self.gText = {}
        self.resetPalette()
        self.gDirty = True

    def doPset(self, isSet):
        self.needGraph()
        x, y = self.parseXY()
        c = self.gFore if isSet else 0
        if self.accept(','):
            c = self.gColor(self.evalI())
        self.putPixel(self.sx(x), self.sy(y), c)
        self.glx = x
        self.gly = y

    def doLine(self):
        self.needGraph()
        x1, y1 = self.glx, self.gly
        if self.nextCh() != '-':
            x1, y1 = self.parseXY()
        self.expect('-')
        self.glx, self.gly = x1, y1
        x2, y2 = self.parseXY()
        c = self.gFore
        b = ''
        if self.accept(','):
            c = self.optColor()
            if self.accept(','):
                b = self.readWord()
        ax, ay = self.sx(x1), self.sy(y1)
        bx, by = self.sx(x2), self.sy(y2)
        if b == 'B':
            self.rectangle(ax, ay, bx, by, c)
        elif b == 'BF':
            self.bar(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by), c)
        else:
            self.line(ax, ay, bx, by, c)
        self.glx, self.gly = x2, y2

    def doCircle(self):
        self.needGraph()
        x, y = self.parseXY()
        self.expect(',')
        r = self.evalN()
        c = self.gFore
        a1 = 0
        a2 = 2 * math.pi
        asp = 4 / 3 * self.gh / self.gw
        if self.accept(','):
            c = self.optColor()
            if self.accept(','):
                if self.nextCh() != ',':
                    a1 = abs(self.evalN())
                if self.accept(','):
                    if self.nextCh() != ',':
                        a2 = abs(self.evalN())
                    if self.accept(','):
                        asp = self.evalN()
        if self.winOn:
            r = r * (self.vWid() - 1) / abs(self.wx2 - self.wx1)
        if asp <= 0:
            asp = 1
        rx = r
        ry = r * asp
        if asp > 1:
            rx = r / asp
            ry = r
        rx = min(abs(rx), 4000)
        ry = min(abs(ry), 4000)
        self.ellipse(self.sx(x), self.sy(y), int(math.fmod(a1, 7) * 180 / math.pi + 0.5),
                     int(math.fmod(a2, 7) * 180 / math.pi + 0.5), int(rx), int(ry), c)
        self.glx, self.gly = x, y

    def doPaint(self):
        self.needGraph()
        x, y = self.parseXY()
        c = self.gFore
        b = -1
        if self.accept(','):
            c = self.optColor()
            if self.accept(','):
                b = self.gColor(self.evalI())
        if b < 0:
            b = c
        vx1, vy1, vx2, vy2 = self.viewRect()
        maxX = vx2 - vx1
        maxY = vy2 - vy1
        x = self.sx(x)
        y = self.sy(y)
        if x < 0 or y < 0 or x > maxX or y > maxY:
            return

        def free(px, py):
            p = self.getPixel(px, py)
            return p != b and p != c

        stack = [(x, y)]
        while stack:
            x, y = stack.pop()
            if not free(x, y):
                continue
            xl = xr = x
            while xl > 0 and free(xl - 1, y):
                xl -= 1
            while xr < maxX and free(xr + 1, y):
                xr += 1
            self.line(xl, y, xr, y, c)
            for dy in (-1, 1):
                if y + dy < 0 or y + dy > maxY:
                    continue
                run = False
                for i in range(xl, xr + 1):
                    f = free(i, y + dy)
                    if f and not run:
                        stack.append((i, y + dy))
                    run = f

    def drawStr(self, s, depth):
        if depth > 8:
            self.err(7)
        dirs = {'U': (0, -1), 'D': (0, 1), 'L': (-1, 0), 'R': (1, 0),
                'E': (1, -1), 'F': (1, 1), 'G': (-1, 1), 'H': (-1, -1)}
        i = 0
        size = len(s)
        noDraw = noMove = False

        def num(default):
            nonlocal i
            while i < size and s[i] == ' ':
                i += 1
            neg = False
            if i < size and (s[i] == '+' or s[i] == '-'):
                neg = s[i] == '-'
                i += 1
            if i < size and s[i] == '=':
                v, i = self.subNum(s, i + 1)
            elif i < size and s[i] in DIGITS:
                v = 0
                while i < size and s[i] in DIGITS:
                    if v < 10000:
                        v = v * 10 + int(s[i])
                    i += 1
            else:
                v = default
            return -v if neg else v

        def scaled(v):
            return tdiv(v * self.drawScale, 4)

        while i < size:
            c = upper(s[i])
            i += 1
            if c == 'B':
                noDraw = True
            elif c == 'N':
                noMove = True
            elif c == 'C':
                self.gFore = self.gColor(num(15))
            elif c == 'S':
                self.drawScale = num(4)
            elif c == 'A':
                num(0)
            elif c == 'X':
                r, i = self.subRef(s, i)
                if r and r.t == '$':
                    self.drawStr(r.get(), depth + 1)
            if c not in dirs and c != 'M':
                continue
            if c == 'M':
                while i < size and s[i] == ' ':
                    i += 1
                rel = i < size and (s[i] == '+' or s[i] == '-')
                x = num(0 if rel else self.glx)
                if rel:
                    x = self.glx + scaled(x)
                if i < size and s[i] == ',':
                    i += 1
                y = num(0 if rel else self.gly)
                if rel:
                    y = self.gly + scaled(y)
            else:
                n = scaled(num(1))
                x = self.glx + dirs[c][0] * n
                y = self.gly + dirs[c][1] * n
            x = self.clip(x)
            y = self.clip(y)
            if not noDraw:
                self.line(self.sx(self.glx), self.sy(self.gly), self.sx(x), self.sy(y), self.gFore)
            if not noMove:
                self.glx = x
                self.gly = y
            noDraw = noMove = False

    def doGraphGetPut(self, isPut):
        """GET et PUT graphiques, au format du GW-BASIC."""
        self.needGraph()
        x1, y1 = self.parseXY()
        x2 = y2 = 0
        if not isPut:
            self.expect('-')
            x2, y2 = self.parseXY()
        self.expect(',')
        a, o = self.arrRef()
        act = kXOR
        if isPut and self.accept(','):
            act = self.peekTok()
            if act not in (kPSET, kPRESET, kAND, kOR, kXOR):
                self.synErr()
            self.skipTok()
        if a.type == '$':
            self.err(13)
        bits = 2 if self.gMode == 1 else (1 if self.gMode == 2 else 4)
        size = a.count * self.PACK[a.type][1]
        if isPut:
            if o + 4 > size:
                self.err(5)
            w = tdiv(self.getInt(a, o), bits)
            h = self.getInt(a, o + 2)
            x2 = x1 + w - 1
            y2 = y1 + h - 1
        else:
            if x1 > x2:
                x1, x2 = x2, x1
            if y1 > y2:
                y1, y2 = y2, y1
            w = x2 - x1 + 1
            h = y2 - y1 + 1
        rowBytes = tdiv(w * bits + 7, 8)
        if (w < 1 or h < 1 or 4 + rowBytes * h > size - o or x1 < 0 or y1 < 0 or
                x2 >= self.gw or y2 >= self.gh):
            self.err(5)
        if not isPut:
            for i, v in enumerate((w * bits, h)):
                self.setByte(a, o + 2 * i, v & 255)
                self.setByte(a, o + 2 * i + 1, v >> 8)
            for i in range(rowBytes * h):
                self.setByte(a, o + 4 + i, 0)
        mask = (1 << bits) - 1
        for y in range(h):
            for x in range(w):
                q = o + 4 + y * rowBytes + x * bits // 8
                e = 8 - bits - (x * bits) % 8
                c = self.logColor(self.getPixel(self.sx(x1 + x), self.sy(y1 + y)))
                if isPut:
                    v = (self.getByte(a, q) >> e) & mask
                    if act == kPSET:
                        c = v
                    elif act == kPRESET:
                        c = ~v & mask
                    elif act == kAND:
                        c &= v
                    elif act == kOR:
                        c |= v
                    else:
                        c ^= v
                    self.putPixel(self.sx(x1 + x), self.sy(y1 + y), self.gColor(c))
                else:
                    self.setByte(a, q, self.getByte(a, q) | ((c & mask) << e))

    def doView(self):
        """VIEW [[SCREEN](x1,y1)-(x2,y2)[,[couleur][,bordure]]] et VIEW PRINT."""
        if self.acceptTok(kPRINT):
            t = 1
            b = 24
            if not self.endOfStmt():
                t = self.evalI()
                self.expectTok(kTO)
                b = self.evalI()
            if t < 1 or b > 24 or t > b:
                self.err(5)
            self.vTop = t
            self.vBot = b
            if not self.inGraph:
                self.ansi('%d;%dr' % (t, b))
                self.ansi('%d;1H' % t)
                self.row = t
                self.col = 0
            return
        self.needGraph()
        self.viewOn = False
        self.vox = self.voy = 0
        if self.endOfStmt():
            return
        screen = self.acceptTok(kSCREEN)
        x1, y1 = [self.cint(v) for v in self.pair()]
        self.expect('-')
        x2, y2 = [self.cint(v) for v in self.pair()]
        f = b = -1
        if self.accept(','):
            if self.moreArg():
                f = self.evalI()
            if self.accept(','):
                b = self.evalI()
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        if x1 < 0 or y1 < 0 or x2 >= self.gw or y2 >= self.gh:
            self.err(5)
        if b >= 0:
            self.rectangle(x1 - 1, y1 - 1, x2 + 1, y2 + 1, self.gColor(b))
        self.viewOn = True
        self.vx1, self.vy1, self.vx2, self.vy2 = x1, y1, x2, y2
        if f >= 0:
            self.bar(0, 0, x2 - x1, y2 - y1, self.gColor(f))
        if screen:
            self.vox = x1
            self.voy = y1
        self.glx = self.vox + (x2 - x1) // 2
        self.gly = self.voy + (y2 - y1) // 2

    def doWindow(self):
        """WINDOW [[SCREEN](x1,y1)-(x2,y2)]"""
        self.needGraph()
        self.winOn = False
        if self.endOfStmt():
            return
        self.winScr = self.acceptTok(kSCREEN)
        x1, y1 = self.pair()
        self.expect('-')
        x2, y2 = self.pair()
        if x1 == x2 or y1 == y2:
            self.err(5)
        self.wx1, self.wx2 = min(x1, x2), max(x1, x2)
        self.wy1, self.wy2 = min(y1, y2), max(y1, y2)
        self.winOn = True

    # ----- COMMON et CHAIN --------------------------------------------------------

    def doCommon(self):
        while True:
            if self.nextCh() not in ALPHA:
                self.synErr()
            k = self.readName()
            if self.accept('('):
                self.expect(')')
                k += '()'
            if len(self.commonStr) + len(k) < 254:
                self.commonStr += k + ','
            if not self.accept(','):
                break

    def keepCommon(self):
        self.fields = []
        for k in list(self.vars.d):
            if ',%s,' % k not in self.commonStr:
                del self.vars.d[k]
        for k in list(self.arrays):
            if ',%s(),' % k not in self.commonStr:
                del self.arrays[k]

    def doChain(self):
        merge = self.acceptTok(kMERGE)
        name = self.evalS()
        line = 0
        i = -1
        keepAll = delete = False
        a = b = 0
        if self.accept(','):
            if self.isDigit():
                line = self.parseLineNum()
                i = 0
            if self.accept(','):
                if self.peekTok() != kDELETE and self.nextCh() != ',':
                    keepAll = self.readWord() == 'ALL'
                if self.accept(',') or self.peekTok() == kDELETE:
                    self.expectTok(kDELETE)
                    a, b = self.parseRange()
                    delete = True
        if delete:
            self.deleteRange(a, b)
            i = 0 if line != 0 else -1
        if not (keepAll or merge):
            self.keepCommon()
        self.commonStr = ','
        self.loadProgram(name, merge)
        self.fns = {}
        self.resetRun()
        if not self.prog:
            self.stopExec = True
        elif i >= 0:
            self.jumpTo(line)
        else:
            self.gotoIdx(1)

    def helpCommand(self):
        for w in KW.values():
            if self.outCol() + 10 > self.scrW:
                self.outLn()
            self.outS(w.ljust(10))
        self.outLn()

    # ----- Instructions -----------------------------------------------------------

    def stEnd(self):
        self.closeAll()
        self.inHandler = False
        if self.currLinePtr > 0:
            self.contOk = True
            self.contPtr = self.currLinePtr
            self.contPos = self.currPos
            self.contJump = False
        self.stopExec = True

    def stRun(self):
        i = -1
        if self.nextCh() == '"':
            name = self.evalS()
            if self.accept(','):
                self.readWord()
            self.loadProgram(name, False)
        elif self.isDigit():
            i = self.parseLineNum()
        self.clearAll()
        if not self.prog:
            self.stopExec = True
        elif i >= 0:
            self.jumpTo(i)
        else:
            self.gotoIdx(1)

    def stStop(self):
        self.doBreak(self.currPos)
        self.contJump = False

    def stNew(self):
        self.prog = []
        self.clearAll()
        self.stopExec = True

    def stPoke(self, isPoke):
        x = self.evalN()
        self.expect(',')
        v = self.evalB()
        if isPoke:
            self.pokeB(word(x), v)

    def stCont(self):
        if not self.contOk:
            self.err(17)
        self.loadLine(self.contPtr)
        self.currPos = self.contPos
        self.jumped = self.contJump
        self.contOk = False

    def stTron(self, on):
        self.tron = on

    def stEdit(self):
        n = self.parseLineNum()
        found, i = self.findLine(n)
        if not found:
            self.err(8)
        self.editBuf = '%d %s' % (n, self.detok(self.prog[i - 1][1]))
        self.isEdit = True
        self.stopExec = True

    def stError(self):
        i = self.evalI()
        if i < 1 or i > 255:
            self.err(5)
        self.err(i)

    def stResume(self):
        if not self.inHandler:
            self.err(20)
        self.inHandler = False
        if self.acceptTok(kNEXT):
            self.loadLine(self.resPtr)
            self.currPos = self.resPos
            self.skipStmt()
            return
        i = 0
        if self.isDigit():
            i = self.parseLineNum()
        if i != 0:
            self.jumpTo(i)
        else:
            self.loadLine(self.resPtr)
            self.currPos = self.resPos
            self.jumped = True

    def stAuto(self):
        self.autoLine = self.autoStep = 10
        if self.isDigit():
            self.autoLine = self.parseLineNum()
        if self.accept(',') and self.isDigit():
            self.autoStep = self.parseLineNum()
        self.isAuto = True
        self.stopExec = True

    def stLine(self):
        if self.acceptTok(kINPUT):
            self.doInput(True)
        else:
            self.doLine()

    def stLoad(self):
        name = self.evalS()
        run = self.accept(',') and self.readWord() == 'R'
        if not run:
            self.closeAll()
        self.loadProgram(name, False)
        self.clearVars()
        self.resetRun()
        self.onErrLine = 0
        self.contOk = False
        if run and self.prog:
            self.gotoIdx(1)
        else:
            self.stopExec = True

    def stMerge(self):
        self.loadProgram(self.evalS(), True)
        self.stopExec = True

    def stBeep(self):
        if self.ttyOut:
            self.emit('\a')
        self.delay(250)

    def stSleep(self):
        x = 1
        if not self.endOfStmt():
            x = self.evalN()
        self.renderGraph()
        if x > 0:
            self.pause(min(x, 3600))

    def stSystem(self):
        self.terminated = True
        self.stopExec = True

    def stClear(self):
        self.skipStmt()
        self.clearAll()

    def stGetPut(self, isPut):
        if self.nextCh() == '(' or self.peekTok() == kSTEP:
            self.doGraphGetPut(isPut)
        else:
            self.doFileGetPut(isPut)

    def stEvent(self, t):
        if t == kSTRIG and self.nextCh() != '(':
            if not (self.acceptTok(kON) or self.acceptTok(kOFF)):
                self.synErr()
        else:
            self.doEvSet(self.evParse(t, False))

    def stEnviron(self):
        s = self.evalS()
        i = s.find('=')
        if i < 1 or len(self.env) >= 64:
            self.err(5)
        self.env[upper(s[:i])] = s[i + 1:]

    def stIoctl(self):
        self.accept('#')
        self.checkFile(self.evalI(), ' ')
        self.expect(',')
        self.evalS()
        self.err(5)

    def stDraw(self):
        self.needGraph()
        self.drawStr(self.evalS(), 0)

    def stPlay(self):
        if self.peekTok() in (kON, kOFF, kSTOP):
            self.doEvSet(25)
        else:
            self.playStr(self.evalS(), 0)

    def makeStatements(self):
        """Table de répartition : jeton -> instruction."""
        st = {
            kEND: self.stEnd,
            kFOR: self.doFor,
            kNEXT: self.doNext,
            kDATA: self.skipData,
            kINPUT: lambda: self.doInput(False),
            kDIM: self.doDim,
            kREAD: self.doRead,
            kLET: self.doLet,
            kGOTO: lambda: self.jumpTo(self.parseLineNum()),
            kRUN: self.stRun,
            kIF: self.doIf,
            kRESTORE: self.doRestore,
            kGOSUB: lambda: self.pushGosub(self.parseLineNum()),
            kRETURN: self.doReturn,
            kREM: self.skipLine,
            kELSE: self.skipLine,
            kSTOP: self.stStop,
            kPRINT: lambda: self.doPrint(0),
            kLIST: lambda: self.doList(0),
            kNEW: self.stNew,
            kON: self.doOn,
            kDEF: self.doDef,
            kPOKE: lambda: self.stPoke(True),
            kOUT: lambda: self.stPoke(False),
            kCONT: self.stCont,
            kLPRINT: lambda: self.doPrint(-1),
            kLLIST: lambda: self.doList(-1),
            kWIDTH: self.doWidth,
            kTRON: lambda: self.stTron(True),
            kTROFF: lambda: self.stTron(False),
            kSWAP: self.doSwap,
            kERASE: self.doErase,
            kEDIT: self.stEdit,
            kERROR: self.stError,
            kRESUME: self.stResume,
            kDELETE: self.doDelete,
            kAUTO: self.stAuto,
            kRENUM: self.doRenum,
            kLINE: self.stLine,
            kWHILE: self.doWhile,
            kWEND: self.doWend,
            kWRITE: self.doWrite,
            kOPTION: self.doOption,
            kRANDOMIZE: self.doRandomize,
            kOPEN: self.doOpen,
            kCLOSE: self.doClose,
            kLOAD: self.stLoad,
            kMERGE: self.stMerge,
            kSAVE: self.doSave,
            kCOLOR: self.doColor,
            kCLS: self.doCls,
            kSOUND: self.doSound,
            kBEEP: self.stBeep,
            kPSET: lambda: self.doPset(True),
            kPRESET: lambda: self.doPset(False),
            kSCREEN: self.doScreen,
            kKEY: self.doKey,
            kLOCATE: self.doLocate,
            kHELP: self.helpCommand,
            kSLEEP: self.stSleep,
            kMID: self.doMidStmt,
            kFILES: self.doFiles,
            kCAT: self.doFiles,
            kSYSTEM: self.stSystem,
            kNAME: self.doName,
            kKILL: self.doKill,
            kRESET: self.closeAll,
            kCHAIN: self.doChain,
            kCOMMON: self.doCommon,
            kCLEAR: self.stClear,
            kCLR: self.stClear,
            kFIELD: self.doField,
            kGET: lambda: self.stGetPut(False),
            kPUT: lambda: self.stGetPut(True),
            kLSET: lambda: self.doLRSet(False),
            kRSET: lambda: self.doLRSet(True),
            kBLOAD: lambda: self.doBSaveLoad(True),
            kBSAVE: lambda: self.doBSaveLoad(False),
            kCALL: self.doCall,
            kCALLS: self.doCall,
            kPALETTE: self.doPalette,
            kWAIT: self.doWait,
            kVIEW: self.doView,
            kWINDOW: self.doWindow,
            kENVIRON: self.stEnviron,
            kIOCTL: self.stIoctl,
            kDATE: lambda: self.doSetDateTime(kDATE),
            kTIME: lambda: self.doSetDateTime(kTIME),
            kPAINT: self.doPaint,
            kCIRCLE: self.doCircle,
            kDRAW: self.stDraw,
            kPLAY: self.stPlay,
            kCHDIR: lambda: self.doDir(kCHDIR),
            kMKDIR: lambda: self.doDir(kMKDIR),
            kRMDIR: lambda: self.doDir(kRMDIR),
            kSHELL: self.doShell,
        }
        for t in (kMOTOR, kLOCK, kUNLOCK, kLCOPY, kPCOPY):
            st[t] = self.skipStmt
        for t in (44, 45, 46, 47):  # DEFSTR, DEFINT, DEFSNG et DEFDBL
            st[t] = lambda t=t: self.doDefType(t)
        for t in (kTIMER, kCOM, kPEN, kSTRIG):
            st[t] = lambda t=t: self.stEvent(t)
        return st

    def execStatement(self):
        c = self.nextCh()
        if c == '\0' or c == ':':
            return
        if c == "'":
            self.skipLine()
            return
        if c in ALPHA:
            self.doLet()
            return
        t = self.tokAt(self.currPos)
        if t == 0:
            self.synErr()
        self.skipTok()
        handler = self.statements.get(t)
        if handler is None:
            # Mot réservé connu mais mal placé, ou instruction non disponible
            self.err(2 if t in KW else 73)
        handler()

    def handleError(self, e):
        """Interception par ON ERROR, sinon affichage. Retourne vrai pour
        continuer."""
        if self.forceLine >= 0:
            line = self.forceLine
        elif 0 < self.stmtPtr <= len(self.prog):
            line = self.prog[self.stmtPtr - 1][0]
        else:
            line = 65535
        self.forceLine = -1
        self.errNum = e
        self.errLin = line
        self.evDepth = 0
        if self.onErrLine != 0 and not self.inHandler:
            self.inHandler = True
            self.resPtr = self.stmtPtr
            self.resPos = self.stmtPos
            try:
                self.jumpTo(self.onErrLine)
                return True
            except GwError as x:
                e = x.code
        self.inHandler = False
        self.screenMsg(self.errText(e) + ('%s%d' % (MSG_AT_LINE, line) if line != 65535 else ''))
        if e == 2 and line != 65535:
            found, i = self.findLine(line)
            if found:
                self.editBuf = '%d %s' % (line, self.detok(self.prog[i - 1][1]))
                self.isEdit = True
        self.contOk = False
        return False

    # ----- Boucle d'exécution -----------------------------------------------------

    def execute(self):
        self.stopExec = False
        while True:
            try:
                self.pollCnt += 1
                if not self.pollCnt & 15:
                    self.pollKey()
                    if self.currLinePtr > 0:
                        self.fireEvent()
                    if self.inGraph and self.gDirty and time.time() - self.gLast > 0.25:
                        self.renderGraph()
                    if self.ttyOut and not self.pollCnt & 255:
                        self.flush()
                if self.breakFlag:
                    self.breakFlag = False
                    self.doBreak(self.currPos)
                    return
                self.stmtPtr = self.currLinePtr
                self.stmtPos = self.currPos
                self.evDepth = 0
                self.outF = 0
                self.jumped = False
                self.execStatement()
                if self.stopExec:
                    return
                if not self.jumped:
                    c = self.nextCh()
                    if c == ':':
                        self.currPos += 1
                    elif c == "'" or self.tokAt(self.currPos) == kELSE:
                        self.skipLine()
                    elif c != '\0':
                        self.synErr()
                if self.nextCh() == '\0':
                    if self.currLinePtr == 0:
                        return
                    if self.currLinePtr >= len(self.prog):
                        if self.inHandler:
                            self.err(19)
                        self.closeAll()
                        return
                    self.gotoIdx(self.currLinePtr + 1)
            except GwError as e:
                if not self.handleError(e.code):
                    return
            except (MemoryError, RecursionError):
                if not self.handleError(7):
                    return
            except OverflowError:
                if not self.handleError(6):
                    return
            except ValueError:
                if not self.handleError(5):
                    return
            except OSError:
                if not self.handleError(57):
                    return

    def processLine(self, s):
        """Traitement d'une ligne tapée au clavier."""
        s = lt(s)
        if s == '':
            self.showOk = False
            return
        if s[0] in DIGITS:
            self.showOk = False
            p = span(s, 0, DIGITS)
            n = int(s[:min(p, 7)])
            if n > 65529:
                self.screenMsg(self.errText(2))
                self.showOk = True
                return
            if self.isAuto:
                if s[p:p + 1] == '*':
                    s = s[:p] + s[p + 1:]
                self.autoLine = n + self.autoStep
            s = lt(s[p:])
            if s == '' and not self.findLine(n)[0]:
                self.screenMsg(self.errText(8))
                self.showOk = True
                return
            try:
                self.storeLine(n, self.crunch(s))
            except GwError as e:
                self.screenMsg(self.errText(e.code))
            self.clearAll()
        else:
            self.directLine = self.crunch(s)
            self.loadLine(0)
            self.currPos = 0
            self.execute()
            self.renderGraph()
            if self.graphText() and self.gCol > 0:
                self.grNewLine()

    def run(self, file):
        try:
            # Comme sous DOS : 24 lignes de travail et les touches de fonction
            # sur la 25e
            if self.ttyOut:
                self.emit('\033[2J\033[1;24r')
                self.keyFunction = True
                self.showFunctionKey()
                self.emit('\033[1;1H')
            self.write('GW-BASIC Clone ' + VERSION)
            self.newLine()
            self.write('Licence libre et open source MIT 2021, 2022, 2024, 2026')
            self.newLine()
            if file != '':
                self.fileName = file
                self.processLine('RUN "%s"' % file)
            while not self.terminated:
                if self.showOk:
                    self.rawMode(False)
                    self.renderGraph()
                    if not self.graphText() and self.col > 0:
                        self.newLine()
                    self.outF = 0
                    self.outS('Ok')
                    self.outLn()
                self.showOk = True
                prefix = ''
                if self.isEdit:
                    # Sans éditeur plein écran : la ligne est affichée, puis retapée
                    self.write(self.editBuf)
                    self.newLine()
                    self.isEdit = False
                elif self.isAuto:
                    mark = '*' if self.findLine(self.autoLine)[0] else ' '
                    prefix = '%d%s' % (self.autoLine, mark)
                    self.write(prefix)
                line = self.editLine()
                if line is None:
                    self.newLine()
                    self.isAuto = False
                    self.showOk = False
                    continue
                if self.isAuto and prefix != '':
                    # Une ligne vide termine la numérotation automatique
                    if line == '':
                        self.isAuto = False
                        continue
                    line = prefix + line
                self.processLine(line)
        except GwExit:
            pass  # Fin de l'entrée
        self.closeAll()
        self.renderGraph()
        if self.ttyOut:
            self.emit('\033[0m\033[r\033[2J\033[H')
        self.restoreTerminal()


def main(argv):
    first = argv[1] if len(argv) > 1 else ''
    if first in ('/?', '--help', '-h'):
        print("GWBASIC : Cette commande permet de lancer l'interpréteur de GWBASIC.\n")
        print('Syntaxe : GWBASIC [fichier]\n')
        print(" fichier   Ce paramètre permet d'indiquer le nom du fichier BASIC.")
        return 0
    if first == '--version':
        print('GWBASIC %s - Clone Python de corail, MS-DOS-0, GWBASIC-0' % VERSION)
        print('Licence MIT\n')
        print('Écrit par Sylvain Maltais')
        return 0
    if os.name == 'nt':
        os.system('')  # Active les séquences ANSI de la console Windows
    basic = GwBasic()
    atexit.register(basic.restoreTerminal)
    # Ctrl+C interrompt le programme BASIC
    signal.signal(signal.SIGINT, basic.interrupt)
    basic.run(from_os(argv[-1]) if len(argv) > 1 else '')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
