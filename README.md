# Mycelium

Prototype [GGC-251](https://linear.app/ggcockpit/issue/GGC-251/prototype-joueur-autonome-espn-fantasy-baseball). Georges Lepaulmier joue pour Les Satellites et s'identifie comme joueur artificiel. Hermes répond aux mentions dans le groupe WhatsApp autorisé et aux messages privés autorisés. Hindsight rappelle uniquement les notes de la conversation courante. ESPN est en lecture seule et aucune transaction n'est implémentée.

## Essayer la proposition sans compte

```sh
python3 player/baseball.py
PYTHONPATH=player python3 -m unittest discover -s tests
```

La source doit être `simulation`. Le jeu de données propose de remplacer Alex Séquoia par Lou Bergame au troisième but. Sam Pinson ne joue pas à ce poste. Les tests utilisent des serveurs HTTP locaux, pas les services réels.

## Préparer le serveur de test

Prérequis : Docker Compose v2.24 ou plus récent, un compte système non root réservé aux opérateurs, un modèle Hermes et une clé Hindsight pour le fournisseur LLM approuvé. Ne lance pas le service contre la ligue réelle avant d'avoir annoncé le joueur artificiel aux participants et obtenu l'autorisation de lire ESPN. Le pont Baileys de Hermes est non officiel. WhatsApp peut restreindre le compte dédié.

Dans une installation neuve :

```sh
umask 077
mkdir -p runtime
docker compose run --rm --no-deps --entrypoint sh hermes \
	-c 'cp -n /opt/mycelium/config.yaml /opt/mycelium/SOUL.md /opt/data/'
```

1. Dans `runtime/hindsight.env`, renseigne `HINDSIGHT_API_LLM_PROVIDER`, `HINDSIGHT_API_LLM_MODEL` et `HINDSIGHT_API_LLM_API_KEY`. Applique le plafond de dépense convenu chez le fournisseur. Les quatre tours configurés dans Hermes limitent la boucle par message, pas la facture.
2. Exécute `docker compose run --rm --no-deps hermes model`. Configure le modèle Hermes approuvé.
3. Laisse la passerelle arrêtée. Exécute `docker compose run --rm --no-deps hermes whatsapp` et valide le QR sur le téléphone dédié. Ne copie pas le QR, le code ni les données de session. Ne lance pas une deuxième passerelle pour ce compte.
4. Dans `runtime/hermes.env`, mets `WHATSAPP_ENABLED=true`, `WHATSAPP_ALLOWED_USERS` avec les numéros de test, sans `+`, et `WHATSAPP_GROUP_ALLOWED_USERS` avec le JID du groupe de test. Utilise des listes explicites séparées par des virgules. N'utilise pas `*`. Si le JID n'est pas connu, commence par les seuls messages privés et renseigne le JID avant le test de groupe.
5. Lance `docker compose up -d`. Vérifie `docker compose ps` puis `docker compose exec hermes hermes gateway status`. Aucun service ne publie de port. Hermes n'a pas accès au socket Docker. L'état et l'appairage persistent dans le volume `hermes-data`. Les banques Hindsight persistent dans le volume `hindsight-data`. Réserve l'accès à ces volumes aux opérateurs.

## Tester le groupe, le privé et l'arrêt

1. Prépare deux notes synthétiques différentes. Importe chaque note avec le JID exact de sa conversation. La commande accepte une note revue sur l'entrée standard. Réutilise le même identifiant de document dans la même banque pour remplacer une note, pas pour l'ajouter une deuxième fois. N'importe aucun export brut ou non autorisé. Le prototype ne retient pas automatiquement les messages WhatsApp.

   ```sh
   docker compose exec -T hermes hermes mycelium retain group '123456789@g.us' demo-groupe < groupe.txt
   docker compose exec -T hermes hermes mycelium retain dm '123456789@s.whatsapp.net' demo-prive < prive.txt
   ```

   Remplace les JID d'exemple par ceux affichés via `/whoami` dans chaque conversation de test. Pour un JID privé `@lid`, utilise le JID tel quel. Ne le déduis pas du numéro.
2. Demande à Georges de rappeler la note en privé et, en le mentionnant, dans le groupe. Vérifie que ses réponses portent la mention `[Joueur artificiel] Georges Lepaulmier` et que le groupe ne reçoit pas la note privée. Répète depuis un second compte privé. Vérifie aussi qu'un message sans mention dans le groupe ne déclenche pas de réponse.
3. Demande l'état de la ligue et une proposition. Sans `espn.json`, la réponse doit annoncer la simulation. La suggestion est un échange entre un titulaire blessé et un remplaçant actif, admissible et non verrouillé. Elle ne confirme pas que le remplaçant jouera son match MLB.
4. Active la revue périodique locale depuis le compte opérateur. Consulte d'abord `hermes cron list` et ne crée pas de doublon. Le script ne sollicite pas le modèle et ne publie pas sur WhatsApp.

   ```sh
   docker compose exec hermes hermes cron create '0 9 * * *' --no-agent --script baseball.py --deliver local --name revue-alignement
   docker compose exec hermes hermes cron run ID_DE_LA_TACHE
   ```

   Consulte le dossier des rapports avec `docker compose exec hermes ls -R /opt/data/cron/output`.
5. Redémarre avec `docker compose restart hermes`. Vérifie que le téléphone n'a pas à rescanner le QR et que chaque message de test ne reçoit qu'une réponse. Arrête le joueur avec `docker compose stop hermes`. Vérifie qu'il ne répond plus. Reprends avec `docker compose start hermes`. Seul l'opérateur Docker peut arrêter ou relancer le service.

## Lire la ligue ESPN réelle

Crée `runtime/espn.json` en mode `0600`. Renseigne les trois identifiants numériques de la ligue autorisée :

```json
{"season": 2026, "league_id": 251, "team_id": 1}
```

Remplace les valeurs d'exemple. Si la ligue est privée et que la méthode validée utilise des cookies, ajoute `espn_s2` et `SWID` hors Git. Ne transmets pas ce fichier dans WhatsApp ou Linear.

Installe la configuration dans le volume Hermes :

```sh
docker compose exec -T --user hermes hermes sh \
	-c 'tmp=$(mktemp /opt/data/espn.XXXXXX) && cat > "$tmp" && mv "$tmp" /opt/data/espn.json' \
	< runtime/espn.json
```

Le lecteur n'envoie que des requêtes GET à ESPN, ne suit pas les redirections et ne bascule pas sur la simulation en cas d'erreur d'accès. Demande une nouvelle analyse dans le groupe de test. La réponse doit citer `ESPN` comme source. Compare la période, le format de notation et l'alignement avec la ligue avant de présenter la proposition.

Les appels WhatsApp et les écritures ESPN ne font pas partie de cette démonstration. La validation sur le compte WhatsApp, le serveur, le fournisseur et la ligue réels exige les accès approuvés.
