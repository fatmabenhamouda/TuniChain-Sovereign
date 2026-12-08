# Rapport technique — Détection des anomalies de télémétrie

## 1. Objectif

Le module `backend/tunisovereign_core/ml_anomaly.py` analyse les mesures de télémétrie des nœuds (humidité du sol, température et débit) afin de signaler des comportements inhabituels. Il met en œuvre deux détecteurs complémentaires :

- **Isolation Forest** : méthode non supervisée qui isole les observations rares dans l'espace des caractéristiques.
- **Rolling Z-Score** : méthode statistique qui compare chaque mesure à une fenêtre d'observations précédentes. La mesure courante n'est pas incluse dans sa propre référence.

La décision combinée déclenche une alerte lorsqu'au moins un des deux détecteurs signale une anomalie (opérateur logique OR).

## 2. Protocole d'évaluation

Deux évaluations reproductibles ont été exécutées :

1. **Benchmark synthétique contrôlé** : 500 observations générées avec des variations diurnes et du bruit aléatoire. 40 anomalies sont injectées de façon déterministe avec une graine fixe.
2. **Fichier de télémétrie du dépôt** : 432 observations regroupées par nœud et horodatage, dont 30 étiquetées comme anomalies. Les observations sont ordonnées chronologiquement ; les 300 premières servent à l'apprentissage d'Isolation Forest et les 132 dernières à l'évaluation.

Les trois méthodes sont comparées sur les mêmes observations de test avec :
- **Précision** = VP / (VP + FP) : part des alertes qui sont correctes.
- **Rappel** = VP / (VP + FN) : part des anomalies réelles détectées.
- **F1-score** : moyenne harmonique de la précision et du rappel.

Les métriques sont calculées avec `zero_division=0`. Les valeurs affichées sont arrondies à quatre décimales.

## 3. Résultats

### 3.1 Benchmark synthétique (500 observations, 40 anomalies injectées)

| Méthode | Anomalies détectées | Précision | Rappel | F1-score |
|---|---:|---:|---:|---:|
| Isolation Forest | 40 | 1,0000 | 1,0000 | 1,0000 |
| Rolling Z-Score | 34 | 0,8824 | 0,7500 | 0,8108 |
| Combinaison (OR) | 44 | 0,9091 | 1,0000 | 0,9524 |

### 3.2 Fichier simulé du dépôt (432 observations)

| Méthode | Anomalies détectées sur le test | Précision | Rappel | F1-score |
|---|---:|---:|---:|---:|
| Isolation Forest | 16 | 0,7500 | 1,0000 | 0,8571 |
| Rolling Z-Score | 24 | 0,4167 | 0,8333 | 0,5556 |
| Combinaison (OR) | 30 | 0,4000 | 1,0000 | 0,5714 |

Le test chronologique contient 132 observations ; les métriques de ce tableau portent sur cette partie de test, et non sur les 432 lignes entières.

## 4. Interprétation

- Sur le benchmark contrôlé, Isolation Forest retrouve les 40 anomalies injectées. Ce résultat élevé est lié à la séparation nette créée par le scénario synthétique ; il ne constitue pas une garantie de performance en conditions réelles.
- Sur le fichier du dépôt, Isolation Forest obtient le meilleur F1-score (0,8571).
- La combinaison atteint un rappel de 1,0000 sur ce fichier : aucune anomalie étiquetée dans la partie test n'est manquée. En contrepartie, sa précision tombe à 0,4000, ce qui signifie que de nombreuses alertes sont des faux positifs.
- La règle OR privilégie donc la sensibilité (rappel) plutôt que la réduction des fausses alertes. Pour un déploiement opérationnel, le seuil et la règle de fusion doivent être ajustés selon le coût d'une fausse alerte et celui d'une anomalie non détectée.

## 5. Limites et précautions

1. Les données sont simulées et ne remplacent pas une validation sur des capteurs réels.
2. Le benchmark synthétique utilise des anomalies injectées artificiellement ; ses scores ne doivent pas être comparés directement aux scores du fichier simulé comme s'il s'agissait du même jeu de données.
3. La séparation chronologique est plus réaliste qu'un mélange aléatoire, mais le jeu d'entraînement reste petit et contient des observations simulées.
4. Le Rolling Z-Score est sensible à la fenêtre, au seuil, aux changements de régime et aux valeurs aberrantes successives.
5. La combinaison OR augmente généralement le rappel, mais peut aussi augmenter les faux positifs.
6. Avant un usage réel, il faut valider les seuils avec des experts du domaine, tester sur plusieurs périodes et surveiller les dérives des capteurs.

## 6. Reproduction

Depuis la racine du dépôt, avec Python 3.11 ou supérieur :

```bash
pip install numpy pandas scikit-learn
python scripts/run_ml_evaluation.py
python -m unittest backend.tunisovereign_core.tests.test_ml_anomaly -v
```

Le script affiche les métriques du benchmark synthétique et du fichier CSV sous forme JSON. Il ne nécessite pas Docker, PostgreSQL, Redis ni le démarrage de Django.

## 7. Fichiers concernés

- `backend/tunisovereign_core/ml_anomaly.py` : implémentation existante des détecteurs et de l'évaluation.
- `backend/tunisovereign_core/tests/test_ml_anomaly.py` : tests unitaires existants.
- `simulator/output/simulated_telemetry.csv` : jeu de données simulé étiqueté.
- `scripts/run_ml_evaluation.py` : script ajouté pour reproduire les deux évaluations.
