---
id: downloads
title: Téléchargements et composants
description: Suivre les installations sans embarquer les grands modèles.
section: Modèles et voix
parent: local-models
order: 21
revision: 2
sourceRevision: 2
---


1. Lancez le téléchargement depuis la fiche du modèle, moteur, voix ou outil. Une sélection seule ne télécharge rien.
2. Ouvrez Téléchargements pour voir files, progression, octets, total disponible et erreurs.
3. Attendez fin et vérification, puis revenez à la fonctionnalité pour utiliser le composant.
4. En cas d’échec, vérifiez job, destination, espace disque et réseau avant reprise.

Les composants à la demande incluent le CLI Claude Code et le codec FFmpeg CyAnnota. Les paquets CyTools sont distincts de leurs moteurs et poids. Une application téléchargée peut demander compte, authentification ou serveur actif. Les réglages lisent les catalogues en cache ; vérifier une release distante est une action explicite.

Les jobs d’installation GGUF sont délégués à CyModelHub : une autre application peut partager la même tâche. Fermer CyAI arrête son affichage de progression sans arrêter le service partagé. Le Hub gère les chemins téléchargés ; le dossier d’import ne concerne que les imports privés.

```callout
{"type": "info", "title": "À retenir", "body": "Totaux et empreintes dépendent de la source officielle. Une taille inconnue n’est pas zéro ; un accusé d’installation n’est pas une fin de téléchargement. Les licences des modèles/moteurs peuvent différer de celle de CyAI."}
```


[Ouvrir les téléchargements](doc:downloads?app-settings=downloads)

## Chapitres associés {#related}

- [Plugins et CyTools](doc:extensions)
- [Modèles locaux et mémoire](doc:local-models)
- [Dictée, synthèse et voix](doc:voice)
