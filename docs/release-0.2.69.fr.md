# 0.2.69 — Agents API et gestion du contexte

**Alpha · Windows x64 · 17 décembre 2026**

- Utilisez les agents API OpenAI et Claude via CyMCPSDK. Selon les autorisations accordées, ils peuvent rechercher du code, appliquer des correctifs, examiner les changements Git, utiliser PowerShell, créer et exécuter des scripts Python, compiler des projets et lancer des tests.
- Suivez les dépenses estimées en dollars par agent et par mission. Réglez les plafonds et vérifiez les tarifs des modèles avant de démarrer une tâche.
- Ouvrez la jauge de contexte du chat pour voir la part utilisée de la fenêtre du modèle. Activé par défaut, le compactage automatique vise 75 % de la capacité connue et tient compte de la place nécessaire pour la réponse et les outils ainsi que des limites du fournisseur.
- Réglez le seuil en pourcentage ou en tokens, désactivez le compactage automatique ou lancez un compactage manuel. Le chat indique les tokens avant et après l’opération, le pourcentage de la fenêtre libéré et le coût estimé lorsque ces données sont disponibles.

## Installation et mises à jour

[Téléchargez l’installeur hors ligne Windows x64](https://github.com/MrMybal/CyAIOrchestrator/releases/download/v0.2.69/CyAIOrchestrator-0.2.69-win-x64-setup.exe) ou utilisez la commande de mise à jour si CyInstaller gère déjà votre installation. La [publication](https://github.com/MrMybal/CyAIOrchestrator/releases/tag/v0.2.69) contient aussi l’installeur en ligne, les archives de l’application et du moteur, les manifestes, la signature et les sommes SHA-256. Le manifeste de mise à jour utilise la clé éditeur Ed25519 existante. Les exécutables Windows ne portent pas de signature Authenticode.

## Limites

L’accès aux API et la facturation dépendent du compte fournisseur. Le compactage peut perdre des détails et consommer des tokens. Certains modèles utilisent un résumé de reprise local. Le coût disponible peut couvrir tout l’appel. Les estimations dépendent des données d’utilisation et des tarifs configurés. Vérifiez les autorisations avant d’exécuter des commandes. Les grands modèles, les CLI des fournisseurs et les moteurs d’inférence facultatifs se téléchargent séparément.

[English](release-0.2.69.md) · [README](../README.fr.md)
