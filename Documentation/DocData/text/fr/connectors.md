---
id: connectors
title: Connecteurs et modèles
description: Connecter un compte, une API ou un moteur local.
section: Premiers pas
parent: start
order: 3
revision: 2
sourceRevision: 2
---


1. Ouvrez Paramètres → Connecteurs. Activez l’intégration et renseignez modèle, exécutable ou adresse.
2. Pour un CLI natif, installez-le et authentifiez-vous. Pour une API, entrez la clé dans le champ dédié.
3. Vérifiez la connexion, actualisez si besoin le catalogue, puis choisissez connecteur et modèle dans la saisie.

| Connecteur | Fonctionnement |
| --- | --- |
| Codex | App Server, sessions natives, streaming et autorisations d’outils prises en charge. |
| Claude Code | CLI/SDK local ; sessions distinctes de Claude Desktop. CLI en téléchargement facultatif. |
| OpenCode | Serveur local ; outils de fichiers approuvés, shell/délégation restreints dans cet adaptateur. |
| OpenAI · API / Claude · API | API Responses / Messages directes : clé API, streaming, images, outils de fichiers et plugins CyAI, contexte local réutilisable et compactage facultatif. Aucun CLI. |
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

Le **compactage automatique** est facultatif. OpenAI utilise `context_management` dans Responses avec le seuil saisi. Claude utilise la bêta `compact-2026-01-12` et un seuil d’au moins 50 000 tokens (vide : défaut Claude). La disponibilité dépend du modèle. Une erreur du fournisseur est affichée sans désactiver silencieusement l’option ni relancer avec un autre mode facturé.

Blocs de compactage, signatures, éléments de raisonnement et phases des messages sont conservés pour la requête suivante. Les consignes système API et celles du projet sont renvoyées séparément de l’historique compactable. Le compactage peut perdre des détails et consomme des tokens API. Les logs enregistrent ses événements ; les compteurs incluent les itérations de compactage et les requêtes de la boucle d’outils, en distinguant contexte actuel et consommation cumulée.

Ces adaptateurs proposent lecture, liste et écriture de fichiers dans les dossiers autorisés, ainsi que la passerelle plugins/MCP CyAI existante. Les écritures suivent les autorisations CyAI ; planification et exercices sans outils gardent leurs restrictions. Une clé API ne fournit pas automatiquement les fonctions shell/sandbox des CLI natifs. Un flux interrompu n’exécute pas d’appel d’outil partiel ; une reprise signale l’incertitude si aucun résultat d’outil n’a été enregistré.

Références : [éligibilité des crédits API OpenAI](https://developers.openai.com/api/docs/guides/chatgpt-api-credits), [compactage OpenAI](https://developers.openai.com/api/docs/guides/compaction), [compactage Claude par seuil](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold).

## Chapitres associés {#related}

- [Modèles locaux et mémoire](doc:local-models)
- [Autorisations et lancement](doc:permissions)
- [Logs, ressources et consommation](doc:diagnostics)
