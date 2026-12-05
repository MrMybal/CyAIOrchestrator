# 0.2.68 — Code Mode et documentation à la demande

- Activer par défaut Code Mode embarqué de CyMCPSDK 0.8.0 lorsqu’il est compilé, ainsi que l’index documentaire à la demande. Les désactivations enregistrées et les profils d’accès sont conservés.
- Découvrir les catégories d’API, charger les schémas nécessaires, enchaîner les API autorisées dans le processus et paginer les résultats grep natifs sans relancer les commandes.
- Livrer le lecteur CyDoc anglais/français, un guide IA et les ressources textuelles du manuel. La découverte de l’index ne charge pas les documents.
- Préserver les fournisseurs de chat, les périmètres privés des agents, l’annulation, la sélection des modèles et les téléchargements optionnels.
- Distribuer une mise à jour Windows CyInstaller compilée localement avec la clé de confiance existante de l’éditeur.

## Installation et mises à jour

Téléchargez le setup hors ligne Windows x64 depuis [la release](https://github.com/MrMybal/CyAIOrchestrator/releases/tag/v0.2.68). CyInstaller gère l’installation, la vérification des mises à jour suivantes, la confirmation du démarrage et le retour arrière. La configuration et les données des projets sont conservées. La release contient le payload complet, le setup web, le moteur, le manifeste de mise à jour, la signature et les empreintes SHA-256.

La confiance du manifeste et du payload CyInstaller utilise Ed25519 ; les exécutables Windows ne sont pas signés Authenticode. Les modèles lourds, moteurs d’inférence et CLI des fournisseurs restent des téléchargements séparés effectués par l’utilisateur.

## Statut et limites

**Alpha.** Windows x64 est la distribution testée. L’exécution Linux/Android n’est pas validée. Les sessions CLI SDK persistantes utilisent DPAPI Windows ; les sessions en mémoire restent utilisables. Les droits, limites de contexte et coûts restent ceux du fournisseur choisi. Cinq tests généraux du SDK utilisant des fixtures restaient non résolus lors de l’audit précédent ; les tests de l’application sont rapportés séparément.

[English](release-0.2.68.md) · [README](../README.fr.md)
