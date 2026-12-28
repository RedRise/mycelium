# Mycelium

Prototype [GGC-251](https://linear.app/ggcockpit/issue/GGC-251/prototype-joueur-autonome-espn-fantasy-baseball). Georges Lepaulmier joue pour Les Satellites. Il répond sans signature aux mentions dans le groupe WhatsApp autorisé et aux messages privés autorisés. Hindsight rappelle uniquement les notes de la conversation courante. ESPN est en lecture seule et aucune transaction n'est implémentée.

## Essayer la proposition sans compte

```sh
python3 player/baseball.py
PYTHONPATH=player python3 -m unittest discover -s tests
```

La source doit être `simulation`. Le jeu de données propose de remplacer Alex Séquoia par Lou Bergame au troisième but. Sam Pinson ne joue pas à ce poste. Les tests utilisent des serveurs HTTP locaux, pas les services réels.

## Rejouer un scénario de Georges

Le banc est indépendant de la passerelle. Chaque essai démarre dans un conteneur neuf, avec un espace de travail en mémoire. Le scénario `lab/third-base.json` fixe le message, l'heure fictive et des souvenirs distincts pour deux privés et un groupe. La ligue reste fictive.

```sh
python3 lab/run.py
python3 lab/run.py --codex-volume mycelium_hermes-data > runtime/essai-a.json
python3 lab/run.py --codex-volume mycelium_hermes-data --soul runtime/SOUL-essai.md > runtime/essai-b.json
```

La première commande vérifie le contexte et la proposition de la fixture sans réseau ni modèle. Les deux autres demandent une réponse à Luna. Le fichier `runtime/SOUL-essai.md` contient la variante à comparer. Chaque exécution est aussi un reset : elle ne réutilise ni session, ni souvenirs du test précédent. Le rapport sépare les appels d'outils de la réponse finale et indique les écarts aux critères du scénario.

Le mode Codex emprunte seulement un jeton d'accès encore valide. Un conteneur sans réseau le lit sur le volume autorisé en lecture seule. Le banc en ligne ne monte pas ce volume et ne reçoit pas le jeton de renouvellement. Il n'a pas accès à la session WhatsApp, à la vraie ligue ni à Hindsight en production. Les souvenirs de test suivent le même cloisonnement que les banques Hindsight, sans solliciter le serveur de mémoire.

Pour tester la mémoire sur un vrai Hindsight, lance `python3 lab/run.py --hindsight`. Docker crée un réseau interne et un volume de test dédiés, puis les retire à la fin. Le test importe deux fois chaque note fictive, vérifie son rappel unique dans la bonne banque et prépare le contexte du scénario. Ce mode utilise le stockage et la recherche de Hindsight sans extraction par un modèle ni clé API. Il ne se combine pas avec une exécution Codex.

Le rapport permet de juger la réponse finale. Il ne valide pas ce que WhatsApp affiche pendant l'exécution ni la cadence de lecture. Pour rejouer une autre situation, passe un fichier JSON du même format avec `--scenario`.

## Démarrer Hermes hors ligne

Utilise Docker Compose v2.24 ou plus récent et un moteur Docker rootless dédié au prototype. Consulte la [revue de sécurité](hermes/SECURITY.md) avant d'activer le réseau. La construction récupère l'image épinglée et les dépendances verrouillées du pont WhatsApp. Le conteneur ne reçoit ni réseau, ni compte, ni clé.

```sh
docker compose up -d --build hermes
docker compose exec hermes /opt/hermes/.venv/bin/hermes gateway status
docker compose stop hermes
```

`docker compose start hermes` relance le conteneur avec le même volume `hermes-data`. Il ne redémarre pas tout seul au démarrage de Docker. En mode hors ligne, l'absence de passerelle de messagerie active est normale. Aucun port n'est publié. Pour consulter les journaux, utilise `docker compose logs hermes`.

## Accéder à la Webapp dans Tailscale

Le conteneur Tailscale `georges` donne une adresse privée à la Webapp sans changer le nom de l'hôte. Le service `hermes-audit` a son propre volume. Il n'a accès ni à la session WhatsApp, ni aux conversations de Georges, ni à ESPN.

1. Crée `runtime/audit.env` avec `MYCELIUM_AUDIT_URL=https://georges.<nom-dns-du-tailnet>.ts.net`, sans barre finale. Consulte le [nom DNS du tailnet](https://login.tailscale.com/admin/dns) et vérifie que MagicDNS et les certificats HTTPS sont activés. Ne mets aucun mot de passe ni jeton dans le fichier.

   ```sh
   audit() { docker compose --env-file runtime/audit.env -f compose.yaml -f compose.audit.yaml "$@"; }
   ```

2. Si aucun mot de passe Hermes n'est enregistré, choisis-en un dans l'invite masquée. Hermes n'en conserve que l'empreinte.

   ```sh
   audit run --rm --no-deps --build hermes-audit webapp password --username admin
   ```

3. Démarre la Webapp et le conteneur Tailscale.

   ```sh
   audit up -d --build georges
   audit logs --follow georges
   ```

4. À la première connexion, ouvre le lien Tailscale affiché dans les journaux. Connecte-toi au tailnet voulu et ajoute `georges`. Si le tailnet exige l'approbation des appareils, approuve `georges` dans [Machines](https://login.tailscale.com/admin/machines). Vérifie que l'adresse DNS attribuée correspond à `MYCELIUM_AUDIT_URL`. Si le nom est déjà occupé, libère-le ou reporte l'adresse attribuée dans le fichier puis relance `audit up -d georges`.
5. Ouvre l'adresse HTTPS suivie de `/login` depuis ton téléphone connecté à Tailscale. Connecte-toi avec `admin` et ton mot de passe Hermes.

Pour arrêter, lance `audit stop georges hermes-audit`. Docker ne publie aucun port sur l'hôte. Garde le volume `georges-state` pour retrouver le même appareil aux prochains démarrages. La Webapp est une interface d'administration, pas une page en lecture seule.

## Déplacer le prototype

Travaille sur la même révision Git sur le nouveau serveur. Si tu n'as pas encore de compte appairé ni de clé configurée, reconstruis et démarre hors ligne sans recopier de volume. Sinon, arrête l'ancienne instance avant la sauvegarde. Le volume contient les conversations, les jetons et la session WhatsApp. Conserve l'archive hors Git et transfère-la par un canal protégé.

Sur l'ancien serveur :

```sh
umask 077
mkdir -p runtime
docker compose stop hermes
docker compose run --rm --no-deps -T --entrypoint tar hermes \
	-C /opt/data -cf - . > runtime/hermes-data.tar
```

Sur le nouveau serveur, restaure dans un volume neuf avant le premier démarrage :

```sh
docker compose build hermes
docker compose run --rm --no-deps -T --entrypoint tar hermes \
	-C /opt/data -xf - < runtime/hermes-data.tar
docker compose up -d hermes
```

Vérifie le démarrage hors ligne avant d'autoriser le réseau. Ne relance pas l'ancienne instance avec le même appairage. Cette procédure ne transfère pas Hindsight.

## Préparer le pilote WhatsApp

Le pont Baileys de Hermes est non officiel. WhatsApp peut restreindre le compte dédié. L'appairage se fait sans modèle et sans démarrer la passerelle. Ne lance ni Hindsight ni la lecture de la ligue dans ce premier pilote.

1. Définis la commande du pilote : `pilot() { docker compose -f compose.yaml -f compose.online.yaml "$@"; }`
2. Exécute `pilot stop hermes`. Choisis une méthode dans un terminal privé.
   - **Code** : lance `pilot run --build --rm --no-deps whatsapp-pair` et saisis le numéro dédié avec son indicatif. Dans WhatsApp, ouvre **Appareils connectés → Connecter un appareil → Utiliser un numéro de téléphone** et saisis le code affiché.
   - **QR** : lance `pilot run --build --rm --no-deps whatsapp-pair --qr` sur un autre écran. Dans WhatsApp, ouvre **Appareils connectés → Connecter un appareil** et scanne le QR affiché.

   Ne partage ni le code ni le QR. Docker ne les journalise pas. La session confirmée est stockée dans `hermes-data` sans remplacer une session existante. La passerelle reste arrêtée.
3. Exécute `pilot run --rm --no-deps hermes model`. Configure le modèle approuvé et son plafond de dépenses chez le fournisseur. La limite de tours Hermes ne borne pas la facture.
4. Dans `runtime/hermes.env` en mode `0600`, mets `WHATSAPP_ENABLED=true` et les numéros de test dans `WHATSAPP_ALLOWED_USERS`, sans `+`. Pour tester un groupe autorisé, ajoute son JID à `WHATSAPP_GROUP_ALLOWED_USERS`. Utilise uniquement des listes explicites séparées par des virgules. N'utilise pas `*`.
5. Exécute `pilot up -d hermes`. Vérifie `pilot ps`, puis teste le privé avant le groupe. `pilot stop hermes` arrête la passerelle.

Le pont et le fournisseur du modèle nécessitent des sorties réseau. Aucun port d'entrée n'est requis. Le Compose en ligne n'impose pas de filtrage des destinations.

## Tester le groupe, le privé et l'arrêt

Après le pilote WhatsApp, le test mémoire nécessite un service Hindsight configuré sur le même projet Compose. Renseigne le fournisseur, le modèle et la clé autorisés dans `runtime/hindsight.env` avec `HINDSIGHT_API_LLM_PROVIDER`, `HINDSIGHT_API_LLM_MODEL` et `HINDSIGHT_API_LLM_API_KEY`. Démarre-le explicitement avec `pilot --profile memory up -d hindsight`.

1. Prépare deux notes synthétiques différentes. Importe chaque note avec le JID exact de sa conversation. La commande accepte une note revue sur l'entrée standard. Réutilise le même identifiant de document dans la même banque pour remplacer une note, pas pour l'ajouter une deuxième fois. N'importe aucun export brut ou non autorisé. Le prototype ne retient pas automatiquement les messages WhatsApp.

   ```sh
   docker compose exec -T hermes hermes mycelium retain group '123456789@g.us' demo-groupe < groupe.txt
   docker compose exec -T hermes hermes mycelium retain dm '123456789@s.whatsapp.net' demo-prive < prive.txt
   ```

   Remplace les JID d'exemple par ceux affichés via `/whoami` dans chaque conversation de test. Pour un JID privé `@lid`, utilise le JID tel quel. Ne le déduis pas du numéro.
2. Demande à Georges de rappeler la note en privé et, en le mentionnant, dans le groupe. Vérifie que ses réponses n'ont pas de préfixe et que le groupe ne reçoit pas la note privée. Répète depuis un second compte privé. Vérifie aussi qu'un message sans mention dans le groupe ne déclenche pas de réponse.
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
docker compose exec -T hermes sh \
	-c 'tmp=$(mktemp /opt/data/espn.XXXXXX) && cat > "$tmp" && mv "$tmp" /opt/data/espn.json' \
	< runtime/espn.json
```

Le lecteur n'envoie que des requêtes GET à ESPN, ne suit pas les redirections et ne bascule pas sur la simulation en cas d'erreur d'accès. Demande une nouvelle analyse dans le groupe de test. La réponse doit citer `ESPN` comme source. Compare la période, le format de notation et l'alignement avec la ligue avant de présenter la proposition.

Les appels WhatsApp et les écritures ESPN ne font pas partie de cette démonstration. La validation sur le compte WhatsApp, le serveur, le fournisseur et la ligue réels exige les accès approuvés.
