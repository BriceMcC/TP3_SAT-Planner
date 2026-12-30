# TP3 – Planificateur SAT avec PDDL4J (exercice 1)

**Auteur :** Brice MC CARTHY

Projet réalisé à partir du squelette
[gaspard-quenard/pddl_sat_planner](https://github.com/gaspard-quenard/pddl_sat_planner).

Le planificateur encode un problème PDDL en formule SAT (CNF), la résout avec
SAT4J, décode le modèle en plan et vérifie ce plan avec VAL. Il est ensuite
comparé au planificateur HSP (A\*) de PDDL4J sur les domaines blocksworld,
depots, gripper et logistics.

## Fichiers créés ou modifiés

| Fichier                                           | État        | Contenu                                                                                                                   |
| ------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------- |
| `src/fr/uga/pddl4j/examples/sat/SATEncoding.java` | **modifié** | Choix des variables, encodage CNF (état initial, but, actions, axiomes de frame, exclusion) et décodage du modèle en plan |
| `scripts/benchmark.py`                            | **créé**    | Lance SAT et HSP sur tous les problèmes et écrit `results/results.csv`                                                    |
| `scripts/plot_results.py`                         | **créé**    | Produit les 8 figures (4 domaines × 2 métriques) dans `results/figures/`                                                  |
| `results/results.csv`, `results/benchmark.log`    | **créé**    | Résultats bruts de notre campagne                                                                                         |
| `results/figures/*.png`                           | **créé**    | Les 8 figures de comparaison                                                                                              |
| `rapport/rapport.pdf`                             | **créé**    | Court rapport : encodage, protocole, figures et analyse                                                                   |
| `README.md`                                       | **modifié** | Ce fichier                                                                                                                |
| `.gitignore`                                      | **modifié** | Ajout des fichiers temporaires Python                                                                                     |

Tous les autres fichiers (`SAT.java`, `Helpers.java`, `lib/`, `benchmarks/`,
`VAL/`, `.vscode/`) viennent du squelette et n'ont **pas** été modifiés.
L'historique git permet de le vérifier : le premier commit contient le
squelette d'origine tel quel.

## Prérequis

- Java ≥ 11 (`java` et `javac` dans le PATH) ;
- Python ≥ 3.8 avec `matplotlib` (`pip install matplotlib`), seulement pour les scripts de comparaison ;
- VAL : le binaire `VAL/Validate` fourni par le squelette est un exécutable **Linux x86-64**
  (voir la section « Validation » plus bas pour Windows/macOS).

## Compilation et exécution

Toutes les commandes se lancent depuis la racine du projet. Seul le séparateur
du classpath change : `:` sous Linux/macOS, `;` sous Windows.

**Linux / macOS**

```bash
javac -d classes -cp "lib/*" src/fr/uga/pddl4j/examples/sat/*.java
java -cp "classes:lib/*" fr.uga.pddl4j.examples.sat.SAT benchmarks/gripper/domain.pddl benchmarks/gripper/p01.pddl
```

**Windows (PowerShell ou cmd)**

```bat
javac -d classes -cp "lib/*" src/fr/uga/pddl4j/examples/sat/*.java
java -cp "classes;lib/*" fr.uga.pddl4j.examples.sat.SAT benchmarks/gripper/domain.pddl benchmarks/gripper/p01.pddl --no-validation
```

Options du planificateur : `-i` (infos sur le problème), `-t <s>` (timeout),
`-V <chemin>` (chemin de VAL), `--no-validation`, `-h`.

### Validation avec VAL

Par défaut, le plan trouvé est vérifié avec `VAL/Validate` et le résultat est
affiché (`VAL: the plan is VALID`). Comme ce binaire ne fonctionne que sous
Linux : sous Windows ou macOS, il faut soit ajouter `--no-validation`, soit
donner une version de VAL compilée pour la machine avec `-V <chemin>`. Si VAL
est introuvable, le planificateur affiche seulement un avertissement et
continue normalement.

## Encodage utilisé

Encodage linéaire du cours (Kautz & Selman, chapitre 7 de _Automated
Planning: theory and practice_) : représentation « regular » des actions,
axiomes de frame explicatifs et axiome d'exclusion complète. Pour un plan de
taille maximale `n`, avec `F` fluents et `A` actions :

- variables : `f_t` (fluent `f` vrai à l'étape `t`, 0 ≤ t ≤ n) numérotée
  `t·F + f + 1`, et `a_t` (action `a` exécutée à l'étape `t`, 0 ≤ t < n) numérotée
  `(n+1)·F + t·A + a + 1` ; soit `(n+1)·F + n·A` variables ;
- état initial : un littéral unitaire par fluent (hypothèse du monde clos) ;
- but : les fluents du but à l'étape `n` (les autres sont libres) ;
- actions : `a_t → pre(a)_t ∧ add(a)_{t+1} ∧ ¬del(a)_{t+1}` ;
- axiomes de frame explicatifs : `¬f_t ∧ f_{t+1} → ∨ {a_t | f ∈ add(a)}` et
  `f_t ∧ ¬f_{t+1} → ∨ {a_t | f ∈ del(a)}` ;
- exclusion complète : `¬a_t ∨ ¬b_t` pour toute paire d'actions.

Une étape peut ne contenir aucune action (l'état est alors recopié grâce aux
axiomes de frame). La formule est donc satisfiable si et seulement s'il existe
un plan d'**au plus** `n` actions. C'est nécessaire, car `SAT.java` double `n`
à chaque essai (1, 2, 4, 8, …). Le détail de chaque clause est documenté dans
la Javadoc de `SATEncoding.java`.

## Comparaison avec HSP

Les scripts sont en Python pur et fonctionnent sous Linux, macOS et Windows
(classpath construit avec `os.pathsep`, chemins avec `os.path.join`). Ils
peuvent être lancés depuis n'importe quel dossier.

```bash
# 1. Compiler le planificateur (voir plus haut), puis lancer les deux planificateurs
#    sur tous les problèmes (60 s par run, 2 runs en parallèle)
python3 scripts/benchmark.py -t 60 -j 2

# 2. Relancer les runs sautés dont le problème a été résolu par l'autre planificateur
python3 scripts/benchmark.py -t 60 -j 2 --fill-skipped

# 3. Générer les 8 figures et un tableau récapitulatif
python3 scripts/plot_results.py -t 60
```

Sous Windows, remplacer `python3` par `python` (ou `py`).

Options utiles de `benchmark.py` : `-d gripper logistics` (domaines), `-p SAT`
(un seul planificateur), `-j 2` (nombre de couples domaine/planificateur
lancés en parallèle), `--max-fails 3` (un planificateur n'est plus lancé sur un
domaine après 3 échecs consécutifs, pour limiter la durée de la campagne),
`--xmx 3g` (mémoire max de chaque JVM). La campagne complète prend environ
1 heure sur une machine à 2 cœurs.

Mesures :

- **temps total** : le « total time » affiché par PDDL4J (parsing +
  instanciation + recherche), identique pour les deux planificateurs. Le temps
  réel du processus (démarrage de la JVM compris) est aussi gardé dans le CSV
  (`wall_time`) ;
- **makespan** : nombre d'actions du plan ;
- pour SAT, colonne `valid` : résultat de VAL.

Sur l'axe X des figures, les problèmes sont triés du plus simple au plus
difficile pour HSP. Les résultats et leur analyse sont dans
`rapport/rapport.pdf`. En résumé, HSP résout 53 problèmes sur 105 contre 32
pour SAT. Il est plus rapide sur tous les problèmes résolus par les deux, et
ses plans sont plus courts. Les 32 plans SAT sont tous validés par VAL.
