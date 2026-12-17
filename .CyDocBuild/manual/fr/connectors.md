---
id: connectors
title: Connecteurs et modèles
description: Connecter un compte, une API ou un moteur local.
section: Premiers pas
parent: start
order: 3
revision: 3
sourceRevision: 3
---


1. Ouvrez Paramètres → Connecteurs. Activez l’intégration et renseignez modèle, exécutable ou adresse.
2. Pour un CLI natif, installez-le et authentifiez-vous. Pour une API, entrez la clé dans le champ dédié.
3. Vérifiez la connexion, actualisez si besoin le catalogue, puis choisissez connecteur et modèle dans la saisie.

| Connecteur | Fonctionnement |
| --- | --- |
| Codex | App Server, sessions natives, streaming et autorisations d’outils prises en charge. |
| Claude Code | CLI/SDK local ; sessions distinctes de Claude Desktop. CLI en téléchargement facultatif. |
| OpenCode | Serveur local ; outils de fichiers approuvés, shell/délégation restreints dans cet adaptateur. |
| OpenAI · API / Claude · API | CyMCPSDK utilise votre clé pour appeler Responses ou Messages. Streaming, images, outils d’agent, reprise locale et compactage du contexte sont disponibles sans CLI. |
| OpenRouter | Clé API et modèle requis ; adaptateur chat-completions. |
| Ollama / CyAI local | Génération locale. CyAI local utilise un moteur llama.cpp et un modèle GGUF téléchargés. |
| Autres adaptateurs natifs | Command Code, CodeBuddy, Antigravity et Devin demandent leur CLI. Antigravity et Devin ne préparent pas les plans d’orchestration dans cette intégration. |

```callout
{"type": "info", "title": "À retenir", "body": "Installé ou configuré ne signifie pas connexion vérifiée. Certaines offres éligibles proposent des crédits API à activer ; utilisez une clé du projet API bénéficiaire. Quotas, modèles et réglages de raisonnement/vitesse dépendent du fournisseur."}
```


[Ouvrir les connecteurs](doc:connectors?app-settings=connectors)

## Options des API directes {#direct-api}

Ouvrez Paramètres → Connecteurs → **OpenAI · API** ou **Claude · API** → Configurer. Indiquez la clé API, le modèle et les tokens de sortie maximum. L’effort facultatif doit être accepté par le modèle. Les champs projet/organisation OpenAI précisent le compte de la clé sans activer eux-mêmes de crédits. Gérez les crédits dans la [facturation API](https://platform.openai.com/settings/organization/billing/overview) ou la [console Claude](https://platform.claude.com/). Les réponses ordinaires des modèles ne communiquent pas le solde restant ; CyAI ne l’invente pas.

**Reprendre le contexte API** conserve l’historique protocolaire dans la base locale, isolé par conversation, modèle, tâche et dossier de travail. Une sélection manuelle de messages, un changement de modèle/compte ou de consignes système essentielles reconstruit un contexte neuf. Ces contextes API ne sont pas des sessions natives Codex/Claude Code à reprendre avec un CLI. Les connecteurs natifs restent disponibles séparément.

Le **compactage automatique** est activé par défaut. Le seuil cible 75 % de la fenêtre connue du modèle et tient compte de la place nécessaire pour la réponse et les outils. Les limites du fournisseur peuvent modifier le seuil effectif. Si le compactage natif est indisponible, la jauge peut indiquer un résumé de reprise local.

Dans le chat, ouvrez la **jauge de contexte** pour choisir un seuil en pourcentage ou en tokens, désactiver le compactage automatique ou lancer un compactage manuel. Le chat indique les tokens avant et après, la part de la fenêtre libérée et le coût estimé en dollars lorsque ces données sont disponibles. Le coût total d’un appel peut inclure d’autres opérations.

Blocs de compactage, signatures, éléments de raisonnement et phases des messages sont conservés pour la requête suivante. Les consignes système API et celles du projet sont renvoyées séparément de l’historique compactable. Le compactage peut perdre des détails et consomme des tokens API. Les logs enregistrent ses événements ; les compteurs incluent les itérations de compactage et les requêtes de la boucle d’outils, en distinguant contexte actuel et consommation cumulée.

Les agents API peuvent rechercher du code, appliquer des correctifs, utiliser Git, exécuter des scripts Python ou des commandes PowerShell et lancer des tests. Les autorisations et les restrictions de chaque tâche restent applicables. Vérifiez les tarifs et les plafonds de dépenses avant de lancer une mission.

Références : [éligibilité des crédits API OpenAI](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), [compactage OpenAI](https://developers.openai.com/api/docs/guides/compaction), [compactage Claude par seuil](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold).

## Chapitres associés {#related}

- [Modèles locaux et mémoire](doc:local-models)
- [Autorisations et lancement](doc:permissions)
- [Logs, ressources et consommation](doc:diagnostics)
