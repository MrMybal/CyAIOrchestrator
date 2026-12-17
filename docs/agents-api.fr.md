# Utiliser un agent API dans CyAI Orchestrator

Dans **Paramètres → Connecteurs**, choisis **OpenAI · API** ou **Claude · API**, active le connecteur, renseigne l’identifiant du modèle et la clé du projet API. Choisis ensuite ce connecteur dans une conversation ou pour une étape de mission. La clé reste dans le coffre Windows. Si une variable d’environnement `OPENAI_API_KEY` ou `ANTHROPIC_API_KEY` existe, elle est prioritaire.

## Compactage automatique

Pour les API directes OpenAI et Claude, **Compactage du contexte** est réglé par défaut sur **Automatique**. Dans **Options API directes**, laisse **Seuil de compactage (tokens)** vide. À chaque étape, CyAI calcule le seuil à partir du modèle réellement choisi. Le relevé d’utilisation affiche le seuil appliqué quand la capacité est connue.

CyAI vise **75 % de la fenêtre**. Si la réponse maximale demandée occupe beaucoup de place, CyAI abaisse le seuil pour réserver cette sortie et 5 % de marge. Le calcul utilise en priorité le catalogue fourni par l’API, puis les capacités publiées par [OpenAI](https://developers.openai.com/api/docs/models/) et [Anthropic](https://platform.claude.com/docs/en/models/overview).

| Fenêtre de contexte | Seuil automatique avec une sortie de 4 096 tokens |
| --- | --- |
| 200 000 | 150 000 |
| 400 000 | 300 000 |
| 1 000 000 | 750 000 |
| 1 050 000 | 787 500 |

Sur les modèles compatibles, [OpenAI Responses](https://developers.openai.com/api/docs/guides/compaction/) ou [Claude Messages](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold) compacte le contexte envoyé au modèle. Ce traitement consomme des tokens. Les messages visibles restent dans CyAI. Claude demande au moins 50 000 tokens pour le déclenchement natif.

Si la capacité est inconnue ou si le modèle ne gère pas le compactage natif, CyAI peut demander un résumé de reprise dans la réponse et le conserver localement. Le contrôle se fait alors entre les tours, selon le dernier usage mesuré ou, si la capacité manque, la cible locale en caractères. Ce mécanisme dépend du résumé fourni par le modèle et des réglages de la conversation.

Un seuil saisi dans les réglages du connecteur s’applique à tous les modèles du connecteur. Vide le champ pour rétablir le calcul automatique. Les choix explicites de désactivation et les seuils existants restent en place. Les réglages de Codex et Claude Code restent indépendants.

### Jauge dans le chat

Sélectionne OpenAI API ou Claude API. Au-dessus du champ de saisie, la barre indique la part du contexte utilisée par la session du modèle. Le trait vertical indique le seuil effectif. Un clic sur la jauge ouvre les réglages pour cette conversation et cette API.

- Choisis **Pourcentage du contexte** et règle le curseur de 1 à 95 %. L’aperçu en tokens tient compte des limites du modèle. Le pourcentage suit les changements de modèle.
- Choisis **Nombre de tokens** pour fixer le seuil. Si tu passes à un modèle dont la capacité est inférieure ou égale à ce seuil, CyAI reprend le calcul automatique pour ce modèle.
- Tu peux aussi désactiver le compactage ou choisir **Réglage du connecteur**. Enregistre pour appliquer ton choix au prochain tour. Une réponse en cours conserve ses réglages.

Le signe **≈** indique une estimation pendant la génération. CyAI la remplace par les compteurs d’entrée, de cache et de sortie du dernier appel dès qu’ils sont disponibles. Les appels successifs aux outils sont comptabilisés séparément pour les dépenses. L’affichage de la jauge seul ne déclenche aucun appel API.

La mention **Contexte compacté** reste dans le fil après un compactage confirmé par l’API ou une reprise effective sur un résumé local. Si l’API ne précise pas la taille du contexte après le compactage, la jauge attend la mesure suivante. Si la capacité du modèle est inconnue, elle affiche le nombre de tokens disponible sans indiquer de pourcentage.

### Lire le bilan du compactage

Chaque nouveau compactage affiche les tokens **avant** et **après**, la réduction et la part de la fenêtre libérée. Par exemple, passer de 80 000 à 20 000 tokens retire 60 000 tokens. Cela réduit le contexte précédent de 75 % et libère 60 % de la fenêtre d’un modèle de 100 000 tokens.

CyAI conserve ces chiffres avec le tarif appliqué au moment du compactage. Le coût en USD est estimé à partir de la consommation de cette opération. Pour [Claude](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold), lorsque la réponse distingue plusieurs étapes, seules les étapes de compactage entrent dans ce coût. Le compteur « Après » exclut alors les tokens générés par la réponse suivante. La jauge tient compte de cette réponse à mesure qu’elle arrive.

Si l’API regroupe le compactage et la réponse sans détailler leur coût, **Coût non isolé** accompagne l’estimation de l’appel complet. Une reprise locale réutilise un résumé déjà généré et affiche le coût supplémentaire de la reprise. La mesure « Après » correspond alors à la première entrée de la session reprise.

Si l’API ne donne pas directement la taille du contexte compacté, CyAI peut demander un comptage de la nouvelle fenêtre. Un tiret indique une mesure indisponible. Les anciens marqueurs sans mesures restent inchangés.

### Compacter à la demande

À droite de la jauge, clique sur **Compacter maintenant** pour compacter la session du modèle sélectionné. Dans une fenêtre étroite, le bouton affiche deux chevrons tournés vers le centre. Il est disponible entre les tours, dès que cette API dispose d’une session réutilisable. Il fonctionne aussi lorsque le compactage automatique est désactivé.

Le clic lance un appel API potentiellement facturé. CyAI applique les plafonds de dépenses et conserve le seuil choisi. Le résultat apparaît dans le fil sous **Contexte compacté manuellement**. La jauge se met à jour après un comptage séparé de la nouvelle session. Si ce comptage échoue, elle attend la prochaine mesure. Les messages visibles restent dans le chat. Le résumé peut omettre des détails ou des pièces jointes. En cas d’échec ou d’annulation avant l’enregistrement, la session précédente reste intacte.

- Pour [OpenAI](https://developers.openai.com/api/docs/guides/compaction), CyAI réutilise la fenêtre complète renvoyée par `/responses/compact`.
- Pour [Claude](https://platform.claude.com/docs/en/build-with-claude/compaction-on-demand), CyAI conserve le résumé signé. Une fois ce résumé présent, CyAI vérifie le seuil automatique avant les tours suivants et peut redemander un résumé.
- Pour les modèles sans compactage à la demande et pour OpenAI avec un plafond de dépenses actif, CyAI demande au modèle un résumé à longueur limitée, sans exécuter d’outils.

## Crédits

- **OpenAI** — dans [Facturation ChatGPT](https://chatgpt.com/settings/billing), active l’avantage API si ton abonnement est éligible. Choisis l’organisation dont tu es propriétaire. Vérifie le versement dans [Credit grants](https://platform.openai.com/settings/organization/billing/credit-grants) puis crée une [clé](https://platform.openai.com/api-keys) dans cette organisation. [Conditions OpenAI](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).
- **Claude** — suis la [procédure Anthropic](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers) et vérifie le crédit promotionnel de l’organisation dans la [console](https://platform.claude.com/spending/billing).

Les sessions natives Codex et Claude Code conservent leurs propres réglages. Le choix du connecteur reste explicite. CyAI ne connaît ni le solde de ton compte ni les dépenses d’autres applications.

## Premier essai Python

1. Dans **Agent de développement**, coche **Exécuter des scripts Python**. Laisse PowerShell et Git décochés si tu n’en as pas besoin.
2. Dans **Exécutables et délais**, indique au besoin le chemin absolu de Python, par exemple `D:\Projet\.venv\Scripts\python.exe`. Sinon CyAI recherche Python dans le PATH. L’interpréteur doit être installé.
3. Dans une conversation de projet, demande « Crée un script Python dans outils/compte.py qui dénombre les fichiers .py du projet, exécute-le puis donne-moi le résultat et le code de sortie. »
4. Vérifie le diff, puis le script, le dossier et les arguments avant d’autoriser l’exécution. Le panneau de mission affiche les sorties et les erreurs.

## Outils et permissions

- La recherche littérale parcourt les fichiers UTF-8 et accepte des motifs de noms de fichiers, des exclusions, la casse, les mots entiers, des lignes de contexte et une pagination. Les fichiers binaires et ceux de plus de 2 Mo sont ignorés. La lecture accepte une plage de lignes.
- Les patchs remplacent des blocs uniques dans un fichier. Le modèle peut demander un aperçu. Une modification concurrente constatée après approbation annule l’écriture. Les écritures suivent la politique de la conversation.
- Les commandes PowerShell, scripts Python et opérations Git nécessitent chacun une autorisation, y compris dans une conversation en approbation automatique. Le dossier de départ est contrôlé. **Les programmes s’exécutent avec les droits de ton compte et peuvent accéder au réseau et à des fichiers hors projet.** Vérifie aussi les dépendances, hooks et scripts du projet. Les sorties peuvent être envoyées au fournisseur et enregistrées dans l’historique.
- PowerShell s’exécute sans profil, sans interaction, dans un nouveau processus par commande. Python reçoit des arguments séparés. Le délai par défaut est de 120 secondes, réglable de 1 à 3 600 secondes. CyAI conserve les derniers 64 Kio de sortie au maximum.
- Git fonctionne dans un dépôt existant et propose état, branches, historique, différences, indexation et commit des fichiers explicitement désignés. Les autres fichiers indexés restent en place. Aucun envoi distant automatique.
- La planification exclut les outils locaux d’écriture et de commande. Les exercices d’évaluation n’ont aucun outil. Les autorisations des plugins MCP restent distinctes.

## Compiler, tester et corriger

Active les contrôles PowerShell et indique au moins une commande. Pour un projet Python, essaie `python -m compileall -q src` et `python -m unittest discover -s tests`. Pour un projet .NET, utilise `dotnet build` et `dotnet test --no-build`. Ces commandes démarrent à la racine de travail et utilisent le PATH de PowerShell. Le chemin Python de l’outil de script ne modifie pas ce PATH.

Active **Vérifier après modification et corriger les échecs** pour que CyAI lance la compilation puis les tests avant d’accepter la réponse finale après une écriture, un patch ou l’exécution d’un script ou d’une commande. En cas d’échec, il renvoie les diagnostics au modèle, puis revérifie le résultat. Deux tentatives de correction sont prévues par défaut. Un refus, une expiration ou un dernier échec arrête l’étape. Les contrôles demandent une confirmation par défaut. Pour les automatiser, coche l’option dédiée et utilise l’approbation automatique de la conversation. Cette option vaut pour tous les projets du connecteur.

## Suivi et plafonds

Les prix sont exprimés en dollars par million de tokens. Le catalogue local utilise les tarifs standard [OpenAI](https://developers.openai.com/api/docs/pricing) et [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) consultés le 17 décembre 2026. Vérifie les tarifs et les éventuelles majorations de ton compte. Tu peux définir trois tarifs personnalisés pour un modèle précis, en saisissant son identifiant, le prix d’entrée, de sortie et de lecture du cache.

Le panneau de mission donne le total et la ventilation par agent. Sans profil, le connecteur identifie l’agent. Les réglages du connecteur affichent le cumul du mois civil UTC. Les reprises et les spécialistes sont comptabilisés. Un astérisque indique une estimation partielle ou une réservation en cours.

Chaque plafond est facultatif. Zéro désactive la limite correspondante.

- Le plafond **par mission** est commun aux deux API directes.
- Le plafond **par agent et mission** s’applique au profil actif dans cette mission, avec la limite du connecteur utilisé.
- Le plafond **mensuel** porte sur le fournisseur dans cette base locale. Le mois UTC peut différer de la période de facturation.

Avec un plafond actif, CyAI demande un comptage d’entrée avant chaque génération, puis réserve le coût estimé de l’entrée avec marge et de la sortie maximale. Les appels parallèles partagent les réservations. Un comptage indisponible, un modèle sans tarif ou un dépassement prévu bloque la génération. Une interruption sans usage confirmé peut laisser une réservation conservatrice. Réduis le maximum de tokens de sortie si la réservation est trop élevée.

Ces limites reposent sur une estimation locale. La consommation réelle peut différer en cas de compactage, de changement de tarifs, de majoration ou de facturation externe. Les coûts des plugins et des programmes lancés hors des deux API directes ne sont pas inclus. Les éventuels crédits achetés peuvent prendre le relais des crédits promotionnels chez le fournisseur.
