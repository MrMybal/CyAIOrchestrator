---
id: local-models
title: Modèles locaux et mémoire
description: Installer un moteur, choisir un GGUF et régler son contexte.
section: Modèles et voix
order: 19
revision: 2
sourceRevision: 2
---


1. Ouvrez Paramètres → Modèles locaux. Choisissez le moteur llama.cpp adapté au CPU/GPU ou configurez Ollama séparément.
2. Dans **Catalogue partagé CyModelHub**, recherchez ou actualisez, puis choisissez **Ajouter aux modèles CyAI**. La sélection vérifie la compatibilité et référence le chemin partagé sans copier les poids. Le bouton de téléchargement Hugging Face confie l’installation au Hub et rejoint une tâche existante si disponible. Les imports privés manuels restent disponibles.
3. Réglez CPU/GPU/hybride, couches GPU, threads et contexte. Les réglages par modèle peuvent remplacer les valeurs globales.
4. Chargez le modèle, suivez son état puis choisissez CyAI local dans la saisie. Arrêtez/déchargez le moteur pour libérer la mémoire.

Le contexte est une capacité locale configurée en tokens, distincte de la longueur de sortie. Architecture et moteur contraignent toujours le contexte utilisable. Un contexte plus grand peut demander beaucoup plus de mémoire de cache KV. Examinez les erreurs réelles plutôt que d’assimiler taille du fichier et RAM/VRAM requise.

```callout
{"type": "info", "title": "À retenir", "body": "Les estimations sont indicatives. Orange signale une marge faible sans interdire à lui seul le chargement. Rouge indique une VRAM totale inférieure à l’estimation, sans prouver le comportement de tous les moteurs. Le chargement réel peut échouer. Le moteur intégré traite une demande à la fois."}
```


[Ouvrir les modèles locaux](doc:local-models?app-settings=local)

## Catalogue partagé {#shared-catalogue}

Installez [CyModelHub avec son setup officiel](https://github.com/MrMybal/CyModelHub/releases/latest). Le client C++ natif découvre son adresse locale et son authentification, puis démarre le service au besoin. S’il ne trouve pas l’exécutable, ouvrez **Chemin du service CyModelHub (facultatif)** dans Modèles locaux, ou définissez `CYMODELHUB_SERVICE` avant de lancer CyAI. Aucun port ni jeton n’est à saisir dans CyAI.

Catalogue, sélection, vérification et installation s’exécutent dans des jobs en arrière-plan ; Téléchargements affiche progression et erreurs. Seul un résultat strict `ready` peut être chargé. Un modèle absent, incomplet, ambigu ou incompatible produit une erreur. Cet écran concerne les moteurs GGUF monofichier de CyAI (llama.cpp / PrismML) ; les autres formats du catalogue ne deviennent pas compatibles par leur seule présence dans le Hub.

CyAI ouvre le chemin d’entrée fourni en lecture seule. Il ne copie, ne déplace et ne supprime pas les poids du Hub. Fermer CyAI ou décharger son moteur d’inférence laisse CyModelHub actif. Les modèles privés et leurs réglages restent disponibles. Le dossier des imports manuels ne change pas le stockage partagé du Hub.

## Chapitres associés {#related}

- [Téléchargements et composants](doc:downloads)
- [Contexte, mémoire et consommation](doc:context)
- [Logs, ressources et consommation](doc:diagnostics)
