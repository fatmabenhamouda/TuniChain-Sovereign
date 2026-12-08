# TuniSovereign-AI — Script de démonstration (5 à 10 minutes)

> Important : ce document est un conducteur de démonstration, pas une preuve d'exécution. Enregistrer l'écran uniquement après avoir lancé et vérifié la stack sur la machine du groupe. Ne pas simuler une transaction comme si elle était réelle.

## Avant l'enregistrement

- Copier .env.example vers .env et remplacer les secrets de développement.
- Lancer docker compose up --build et attendre l'état sain de PostgreSQL et le déploiement du contrat.
- Vérifier l'API sur http://localhost:8000, Streamlit sur http://localhost:8501 et n8n sur http://localhost:5678.
- Importer workflows/tunisovereign_n8n_boundary_workflow.json dans n8n et activer le workflow.
- Vérifier qu'un node_code existe réellement en base et qu'un compte utilisateur autorisé appartient à la coopérative correspondante.
- Garder les mots de passe, clés privées et tokens hors de la capture.

## Conducteur chronométré

### 0:00–0:45 — Contexte
Présenter le problème : suivi de ressources partagées, mesures de capteurs, demandes en langage naturel et contrôle des quotas. Préciser qu'il s'agit d'un prototype académique.

### 0:45–1:45 — Architecture
Montrer le schéma d'architecture et situer Django/DRF, GraphQL, gRPC, ML, LangGraph, FastMCP, Solidity/Anvil, Streamlit et n8n.

### 1:45–2:45 — Données et API
Présenter les modèles StakeholderUser, CooperativeUnit, CooperativeMembership, ResourceNodePlot et TelemetryReading. Montrer l'authentification JWT et expliquer les rôles.

### 2:45–4:30 — Agent Darja
Dans Streamlit, saisir une demande Darja, utiliser un node_code réellement présent et modifier les mesures. Lancer le graphe. Expliquer l'intention extraite, l'analyse d'anomalie, le contexte MCP, le calcul de quota et le contrôle de conformité.

### 4:30–5:30 — Blockchain
Montrer le hash de commitment et le reçu de transaction Anvil seulement si la transaction a réellement été exécutée. Dire clairement : engagement salted SHA-256 + contrôle de quota dans le contrat, pas preuve zero-knowledge cryptographique.

### 5:30–6:30 — n8n
Appeler le webhook actif avec un POST JSON contenant severity: CRITICAL, puis un événement normal. Montrer les deux branches et les réponses HTTP. Ne pas prétendre qu'un email/SMS est envoyé : le workflow actuel accuse réception seulement.

### 6:30–7:30 — Tests et limites
Montrer GitHub Actions et les tests. Distinguer tests automatisés, benchmark synthétique et exécution réelle. Mentionner que le dashboard reste un prototype avec des métriques de présentation fixes et sans vues historiques live.

### 7:30–8:00 — Conclusion
Résumer les composants intégrés et les améliorations futures : intégration n8n sortante, alertes externes, dashboard alimenté par les données live, validation complète de l'authentification GraphQL.

## Checklist après enregistrement

- La vidéo dure entre 5 et 10 minutes.
- Les écrans montrent une exécution réelle, pas seulement des exemples statiques.
- Aucun secret ou token n'est visible.
- Les résultats affichés correspondent à l'exécution enregistrée.
- Le fichier MP4 est lisible et inclus dans l'archive finale.
