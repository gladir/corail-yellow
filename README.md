# Corail-Yellow
Corail-Yellow est un suite d'utilitaires écrit en Python. Dans le même ordre d'idée que le projet <a href="https://github.com/gladir/corail">Corail</a> contenant une suite d'utilitaire le projet Corail-Yellow ce veut uniquement des utilitaires proposés pour le langage de programmation. De plus, il s'agit de script ayant pour but d'être exécuter en ligne de commande et non pas pour une page Web.

Chaque script est autonome : il ne nécessite que <code>python3</code>, sans aucune dépendance.

<h2>Liste des fichiers</h2>

Voici la liste des différents fichiers proposés dans Corail-Yellow :

<table>
		<tr>
			<th>Nom</th>
			<th>Description</th>
		</tr>
		<tr>
			<td><b>acalc.py</b></td>
			<td>Cette commande permet de lancer la calculatrice arithmétique.</td>
		</tr>
		<tr>
			<td><b>gwbasic.py</b></td>
			<td>Cette commande permet de lancer l'interpréteur GW-BASIC.</td>
		</tr>
</table>

<h2>Utilisation</h2>

<h3>acalc.py</h3>

Évaluer une expression (les guillemets évitent que l'interpréteur de commandes interprète les caractères spéciaux) :

```bash
python3 acalc.py "(2+3)*4"
```

Choisir le format de sortie avec <code>/t:D</code>, <code>/t:B</code>, <code>/t:O</code>, <code>/t:X</code> ou <code>/t:A</code> (tous les formats) :

```bash
python3 acalc.py /t:X "200+55"
```

Les nombres peuvent être préfixés par <code>B</code> (binaire), <code>O</code> (octal) ou <code>X</code> (hexadécimal). Le résultat est arrondi à l'entier.

<h3>gwbasic.py</h3>

Lancer l'interpréteur :

```bash
python3 gwbasic.py
```

Exécuter un programme BASIC (l'extension <code>.BAS</code> est ajoutée au besoin) :

```bash
python3 gwbasic.py programme.bas
```

La commande <code>SYSTEM</code> permet de quitter l'interpréteur et <code>Ctrl+C</code> d'interrompre un programme.
