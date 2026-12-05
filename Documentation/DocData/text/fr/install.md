---
id: install
title: Installation et cycle de vie
description: Installer, démarrer, mettre à jour et fermer l’application.
section: Premiers pas
parent: start
order: 1
revision: 2
sourceRevision: 2
---


1. Téléchargez l’installateur Windows depuis les Releases GitHub du projet et lancez-le. En portable, conservez tout le dossier, y compris _internal.
2. Vérifiez la présence de Microsoft Edge WebView2. Ouvrez le raccourci CyAI. L’anglais est utilisé par défaut, sauf préférence déjà enregistrée.
3. Configurez un connecteur ou installez moteur et modèle locaux. Les poids des modèles et moteurs facultatifs se téléchargent séparément.

Fermer la fenêtre masque CyAI dans la zone de notification Windows. Un double-clic sur l’icône la rouvre. Quitter arrête le service lancé par cette instance, avec confirmation si un travail est actif. Un service lancé séparément reste indépendant. Fermer un onglet navigateur n’arrête ni le service ni ses missions.

Les données sont séparées du programme. Arrêtez les travaux et créez une sauvegarde avant mise à jour ; sauvegardez séparément les dossiers de projets. Installez la version et vérifiez le numéro dans la barre latérale. L’exécutable Windows n’est actuellement pas signé.

```callout
{"type": "info", "title": "À retenir", "body": "Le mode source nécessite Python 3.11+. Lancez python -m cyai, ou python -m cyai.desktop pour la fenêtre. Adresse par défaut : http://127.0.0.1:8766. Changer le port change aussi les adresses des clients."}
```


## Mises à jour CyInstaller {#updates}

À partir de 0.2.67, les installations de bureau gérées utilisent CyInstaller pour la recherche des versions, les signatures, les téléchargements, le remplacement et le retour arrière. Utilisez **Paramètres → Application Windows** ou **Rechercher des mises à jour** dans le menu de notification. Ouvrir la fenêtre CyInstaller permet de continuer à travailler jusqu’à l’acceptation d’une mise à jour. Les missions actives nécessitent toujours une décision de fermeture normale ; les arrêter n’annule pas leurs effets. Le brouillon est enregistré avant fermeture.

Pour une installation ancienne ou portable, fermez l’ancienne application puis lancez le premier setup CyInstaller hors ligne dans le dossier distinct proposé **CyAIOrchestrator-CyInstaller**. Sauvegardez auparavant configuration et projets. L’ancien dossier du programme n’est pas supprimé automatiquement ; le pointeur de configuration existant et les emplacements de données externes restent utilisés. Ne choisissez pas une destination occupée. Un moteur ou reçu manquant nécessite un setup ou une réparation ; l’application ne revient pas à son ancien updater.

Un lancement géré appelle startup, confirme après le démarrage de l’interface et du service local, puis recherche automatiquement selon l’intervalle configuré. Une recherche explicite ignore cet intervalle. Une erreur de recherche reste une erreur. Les compilations de développement désactivent les recherches automatiques. Les métadonnées de mise à jour signées par CyInstaller sont distinctes d’Authenticode : l’EXE ne porte toujours pas de signature Authenticode. La mise à jour en ligne exige une release applicative signée publiée ; créer le paquet localement ne publie pas la release.

## Chapitres associés {#related}

- [Téléchargements et composants](doc:downloads)
- [Historique, exports et sauvegardes](doc:backups)
- [Paramètres, langue et dossiers](doc:settings)
