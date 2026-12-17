# Connexions IA de CyAI Orchestrator

CyAI utilise CyMCPSDK **0.8.0** à la révision `721df76c33e49d7d7b05bb55dc388e2b2207184b`. La passerelle C++ est compilée dans `cyai_mcp.dll`. Les douze connecteurs du registre CyAI utilisent cette passerelle. Le niveau d’intégration dépend des fonctions que chaque fournisseur expose dans cette révision.

## Vérifier l’installation

Depuis le dossier de l’application Windows, exécuter `./CyAI-CLI.exe sdk` dans PowerShell. Les champs `available` et `ai` doivent valoir `true`. Une ancienne DLL peut afficher la même version du SDK sans exposer l’interface IA. Dans ce cas, reconstruire le client avec le [guide de compilation](cymcpsdk-cyinstaller.md). La création du paquet Windows contrôle aussi la présence de cette interface.

Les clés, projets, autorisations, tarifs et plafonds existants restent dans CyAI. Les CLI conservent leurs comptes et doivent être installés séparément. La connexion interactive au compte Claude ouvre toujours le terminal de l’utilisateur. Les téléchargements de logiciels, modèles et voix utilisent leurs mécanismes habituels.

## Chemin suivi par les requêtes

| Connecteurs | Module CyMCPSDK | Rôle de CyAI |
| --- | --- | --- |
| OpenAI Responses et Claude Messages sans options étendues | `CyMCP::AI` avec `ProviderRegistry` et `ApiProvider` | Fournit le contexte et les outils autorisés, approuve chaque opération, enregistre les réponses, les résultats et le coût de chaque tour. |
| OpenAI et Claude avec plafond, compactage, effort de raisonnement, projet ou organisation | `HttpClient` de CyMCPSDK | Construit les paramètres étendus, traite les événements SSE et réserve le coût avant chaque appel soumis à un plafond. Le catalogue OpenAI avec identification du projet ou de l’organisation utilise également ce client. |
| OpenRouter, Ollama et moteur local llama.cpp | `CyMCP::AI`, puis `Process` et `HttpClient` pour démarrer le serveur llama.cpp et vérifier sa disponibilité | Sélectionne les modèles, contrôle l’accès local et achemine les demandes d’outils vers la passerelle MCP. |
| Codex | `Process` | Pilote le protocole JSON-RPC de l’App Server et gère les permissions, le périmètre des fichiers, les sessions et les demandes MCP. |
| Claude Code | `Process` comme transport du client Python `claude-agent-sdk` | Conserve les contrôles avant et après outil, ainsi que l’approbation interactive. La sérialisation des options dépend de la version Python épinglée. |
| OpenCode | `Process` et `HttpClient` sur la boucle locale | Initialise le serveur, suit les messages, accepte ou refuse les demandes, reprend ou interrompt une session. |
| Command Code, CodeBuddy, Antigravity et Devin | `Process` | Prépare les paramètres propres au CLI, transmet les instructions et interprète les événements de session. |

Le compactage automatique est activé par défaut pour les deux API directes. Lorsque le modèle prend en charge le compactage natif, CyAI utilise le client HTTP de CyMCPSDK pour transmettre le seuil calculé par `cyai/api_compaction.py`. Le choix du chemin précède la requête. Une erreur de génération ne déclenche aucun renvoi sur un autre transport. Avec un plafond, CyAI compte les tokens et réserve le coût avant chaque génération, y compris après un outil. Un échec du comptage bloque l’envoi. Les seuils et les limites sont décrits dans le [guide des agents API](agents-api.fr.md).

Les processus enfants reçoivent des valeurs vides pour les clés API et les variables privées CyAI héritées. Seul le relais Node intégré reçoit explicitement son URL locale et son jeton temporaire de mission. Les commandes PowerShell, Python et Git exécutées à la demande d’un agent restent soumises aux règles du projet.

## Travail proposé pour l’agent CyMCPSDK

Les références ci-dessous concernent le dépôt du SDK, à la révision indiquée en tête.

| Priorité | Extension demandée | Critère de validation |
| --- | --- | --- |
| 1 | Dans `include/cymcp/ai.hpp` et `src/api.cpp`, exposer le comptage des tokens et un contrôle bloquant avant chaque requête de génération. Associer l’usage déjà émis par `UsageUpdated` à un identifiant de requête, au modèle effectivement servi et à un état final. | Un appel d’outil suivi d’une génération produit deux contrôles et deux relevés distincts. Un refus au second contrôle empêche l’envoi et préserve le premier relevé. |
| 1 | Exposer les en-têtes de projet et d’organisation OpenAI, l’effort par modèle, le compactage natif des deux API et une interface publique de reprise des blocs bruts. | Préserver le raisonnement chiffré, les signatures, les résumés et les résultats d’outils sans dépendre du champ interne `_cymcp_native`. Continuer un historique créé avant la migration sans rejouer un outil. |
| 1 | Compléter les options Codex avec les permissions par racine, les chemins protégés et les paramètres par tour. Pour Claude Code, exposer les validations avant et après outil et les demandes d’autorisation en temps réel. | Une lecture hors périmètre et une écriture refusée restent bloquées, y compris en reprise de session. Le mode plan conserve ses restrictions. |
| 2 | Exposer OpenCode en mode serveur avec gestion des demandes de permission. Accepter `PATCH` dans `src/http.cpp`. | Créer une session, reprendre celle-ci, changer son titre et refuser une demande sans interrompre la réponse. Aujourd’hui le titre distant est fixé à la création et conservé en reprise. |
| 2 | Exposer le PID du processus enfant dans `include/cymcp/process.hpp`. | Identifier le bon serveur local pour la RAM et la VRAM quand plusieurs moteurs tournent. En attendant, Windows doit identifier un unique nouveau processus correspondant au nom du serveur pour attribuer ses mesures. |
| 3 | Couvrir les options de planification et de reprise des CLI secondaires, la transmission de grands prompts et le protocole d’export de session de Devin. | Les mêmes scénarios passent via les fournisseurs de haut niveau sans élargir les permissions. |

## Validation locale

Les tests de `tests/test_sdk_ai.py`, `tests/test_api_agent.py` et `tests/test_local_mcp.py` utilisent la véritable DLL, des serveurs HTTP locaux et des processus temporaires. Ils couvrent notamment les catalogues, le refus des outils, la reprise, la facturation, les limites, la correction après vérification et l’annulation sans données entrantes. Ils ne sollicitent aucun compte fournisseur.

```powershell
python -B -m unittest discover -s tests -p test_sdk_ai.py
python -B -m unittest discover -s tests -p test_api*.py
python -B -m unittest discover -s tests -p test_local_mcp.py
```
