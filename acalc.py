#!/usr/bin/env python3
"""
@name: acalc.py
@author: Sylvain Maltais (support@gladir.com)
@created: 2026
@website(https://www.gladir.com/corail)
@abstract(Target: Python 3)
"""

import math
import re
import sys

# Codes d'erreur
ERREUR_EXPRESSION = 1
ERREUR_DIVISION = 2
ERREUR_FONCTION = 3
ERREUR_PARENTHESES = 4

MESSAGES = {
    ERREUR_EXPRESSION: "Erreur: Expression invalide",
    ERREUR_DIVISION: "Erreur: Division par zero",
    ERREUR_FONCTION: "Erreur: Fonction non reconnue",
    ERREUR_PARENTHESES: "Erreur: Parentheses non equilibrees",
}

# Types de jetons (les parenthèses et ';' sont leur propre type)
NOMBRE = "nombre"
OPERATEUR = "operateur"
FONCTION = "fonction"
FIN = "fin"

PRIORITES = {
    "+": 1, "-": 1,
    "*": 2, "/": 2, "%": 2,
    "&": 3, ":": 3, "^": 3,
    "{": 4, "}": 4,
}

MOTIF_JETON = re.compile(r"[ \t]*(?:([0-9]+)|([A-Za-z][A-Za-z0-9]*)|([-+*/%&:^{}();]))")
PREFIXES = (
    (re.compile(r"B([01]+)"), 2),
    (re.compile(r"O([0-7]+)"), 8),
    (re.compile(r"X([0-9A-F]+)"), 16),
)


class ErreurCalcul(Exception):
    def __init__(self, code):
        super().__init__(MESSAGES[code])
        self.code = code


def convertir_nombre(chiffres, base):
    """Convertit une suite de chiffres en réel (infini si trop grand)."""
    if base == 10:
        return float(chiffres)
    try:
        return float(int(chiffres, base))
    except OverflowError:
        return math.inf


def analyser_jetons(expression):
    """
    Découpe l'expression en une liste de jetons (type, valeur).
    Les nombres sont décimaux, ou préfixés par B (binaire), O (octal)
    ou X (hexadécimal).
    """
    jetons = []
    position = 0
    longueur = len(expression.rstrip(" \t"))
    while position < longueur:
        m = MOTIF_JETON.match(expression, position)
        if not m:
            raise ErreurCalcul(ERREUR_EXPRESSION)
        position = m.end()
        nombre, mot, symbole = m.groups()
        if symbole is not None:
            jetons.append((symbole if symbole in "();" else OPERATEUR, symbole))
        elif mot is not None:
            mot = mot.upper()
            for motif, base in PREFIXES:
                n = motif.fullmatch(mot)
                if n:
                    jetons.append((NOMBRE, convertir_nombre(n.group(1), base)))
                    break
            else:
                jetons.append((FONCTION, mot))
        else:
            jetons.append((NOMBRE, convertir_nombre(nombre, 10)))
    jetons.append((FIN, ""))
    return jetons


def calculer_fonction(nom, x):
    if nom == "ABS":
        return abs(x)
    if nom == "SQRT":
        if x < 0:
            raise ErreurCalcul(ERREUR_DIVISION)
        return math.sqrt(x)
    if nom in ("SIN", "COS", "TAN"):
        if not math.isfinite(x):
            return math.nan
        return getattr(math, nom.lower())(x)
    if nom in ("MAX", "MIN"):
        return x
    if nom == "PI":
        return 3.14159265359
    raise ErreurCalcul(ERREUR_FONCTION)


def tronquer(valeur):
    """Convertit un nombre réel en entier pour les opérateurs entiers."""
    if not math.isfinite(valeur) or abs(valeur) >= 9.2e18:
        raise ErreurCalcul(ERREUR_EXPRESSION)
    return int(valeur)


def signer_64_bits(entier):
    """Ramène un entier dans l'intervalle d'un entier signé de 64 bits."""
    return (entier + 2**63) % 2**64 - 2**63


def appliquer_operateur(valeurs, operateurs):
    """Retire un opérateur de la pile et l'applique aux deux dernières valeurs."""
    operateur = operateurs.pop()
    if len(valeurs) < 2:
        raise ErreurCalcul(ERREUR_EXPRESSION)
    b = valeurs.pop()
    a = valeurs.pop()
    if operateur == "+":
        resultat = a + b
    elif operateur == "-":
        resultat = a - b
    elif operateur == "*":
        resultat = a * b
    elif operateur == "/":
        if b == 0:
            raise ErreurCalcul(ERREUR_DIVISION)
        resultat = a / b
    elif operateur == "%":
        diviseur = tronquer(b)
        if diviseur == 0:
            raise ErreurCalcul(ERREUR_DIVISION)
        dividende = tronquer(a)
        # Le reste prend le signe du dividende, comme le mod du Pascal
        resultat = abs(dividende) % abs(diviseur)
        if dividende < 0:
            resultat = -resultat
    elif operateur == "&":
        resultat = tronquer(a) & tronquer(b)
    elif operateur == ":":
        resultat = tronquer(a) | tronquer(b)
    elif operateur == "^":
        resultat = tronquer(a) ^ tronquer(b)
    elif operateur == "{":
        decalage = tronquer(b) & 63
        resultat = signer_64_bits(tronquer(a) << decalage)
    else:  # '}' : décalage logique, comme le shr du Pascal
        decalage = tronquer(b) & 63
        resultat = tronquer(a)
        if decalage > 0:
            resultat = (resultat % 2**64) >> decalage
    valeurs.append(float(resultat))


def evaluer(expression):
    jetons = analyser_jetons(expression)
    valeurs = []
    operateurs = []
    i = 0
    while jetons[i][0] != FIN:
        genre, valeur = jetons[i]
        if genre == NOMBRE:
            valeurs.append(valeur)
        elif genre == OPERATEUR:
            while operateurs and PRIORITES.get(operateurs[-1], 0) >= PRIORITES[valeur]:
                appliquer_operateur(valeurs, operateurs)
            operateurs.append(valeur)
        elif genre == FONCTION:
            # Une fonction n'accepte qu'un nombre : NOM(nombre)
            if jetons[i + 1][0] != "(" or jetons[i + 2][0] != NOMBRE:
                raise ErreurCalcul(ERREUR_EXPRESSION)
            valeurs.append(float(calculer_fonction(valeur, jetons[i + 2][1])))
            if jetons[i + 3][0] != ")":
                raise ErreurCalcul(ERREUR_EXPRESSION)
            i += 3
        elif genre == "(":
            operateurs.append(valeur)
        elif genre == ")":
            while operateurs and operateurs[-1] != "(":
                appliquer_operateur(valeurs, operateurs)
            if not operateurs:
                raise ErreurCalcul(ERREUR_PARENTHESES)
            operateurs.pop()
        # Le séparateur ';' est ignoré
        i += 1
    while operateurs:
        if operateurs[-1] == "(":
            raise ErreurCalcul(ERREUR_PARENTHESES)
        appliquer_operateur(valeurs, operateurs)
    if len(valeurs) != 1 or not math.isfinite(valeurs[0]):
        raise ErreurCalcul(ERREUR_EXPRESSION)
    return valeurs[0]


def arrondir(valeur):
    """Arrondit à l'entier, les demies s'éloignant de zéro."""
    fraction, entier = math.modf(valeur)
    if abs(fraction) >= 0.5:
        entier += math.copysign(1.0, valeur)
    return entier


def formater_resultat(valeur, base):
    """Formate le résultat, arrondi à l'entier, dans la base demandée."""
    entier = arrondir(valeur)
    if base == 10:
        return str(int(entier))
    specification = {2: "b", 8: "o", 16: "X"}[base]
    return format(tronquer(entier), specification)


def afficher_resultat(valeur, format_sortie):
    formats = {"D": (10, "D"), "B": (2, "B"), "O": (8, "O"), "X": (16, "H")}
    if format_sortie == "A":
        for base, suffixe in formats.values():
            print(formater_resultat(valeur, base) + suffixe)
    elif format_sortie != "D" and format_sortie in formats:
        base, suffixe = formats[format_sortie]
        print(formater_resultat(valeur, base) + suffixe)
    else:
        print(formater_resultat(valeur, 10))


def afficher_aide():
    print("ACALC - Cette commande permet de lancer la calculatrice arithmetique")
    print()
    print("Syntaxe: ACALC [/t[:format]]expression [/?]")
    print()
    print("  /t[:format]  Format de sortie (D,B,O,X,A)")
    print("  expression   Expression mathematique")
    print("  /?           Affiche cette aide")


def main(arguments):
    if arguments and arguments[0] in ("/?", "--help", "-h", "/h", "/H"):
        afficher_aide()
        return 0

    format_sortie = "D"
    expression = ""
    for argument in arguments:
        if argument[:2].upper() == "/T":
            if len(argument) >= 4:
                format_sortie = argument[3].upper()
        else:
            expression += argument

    try:
        afficher_resultat(evaluer(expression), format_sortie)
    except ErreurCalcul as erreur:
        print(MESSAGES[erreur.code])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
