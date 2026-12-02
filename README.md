# AAD2027 — Assistant Artistique Digital (Python)

Portage Python du sketch Processing `AssistantArtistiqueDigital23`.
À partir d'une image, il génère des tracés pour traceur :

- **Spirale** : une spirale dont l'amplitude du zigzag dépend de la luminosité ;
- **Tracer le contour** : les contours des aplats de l'image postérisée,
  simplifiables puis adoucis en courbes ;
- **Lignes** : des lignes parallèles ondulées, avec les mêmes réglages que la
  spirale et un angle réglable ;
- **Pointillisme** : des cercles, carrés ou triangles répartis selon les tons
  (*adaptive stippling*), vides ou hachurés ;
- **Sketch** : des traits continus façon crayonné, qui partent du plus sombre et
  « effacent » ce qu'ils couvrent (inspiré de DrawingBotV3) ;
- **Lignes de flux** : des lignes qui épousent les contours et les dégradés,
  serrées dans le sombre, écartées dans le clair, sans jamais se toucher ;
- **Création** : des SVG artistiques génératifs, sans image : lignes radiales
  (d'après *Rad Lines*), spirographe, figures de Lissajous, harmonographe, champ de flux ;
- **Assemblage** : la dernière vectorisation et la création réunies en un seul
  dessin, sans superposition (opération booléenne).


> L'application s'appelait auparavant **EATYone** : ses projets `.eatyone` se
> rouvrent toujours (ils sont réenregistrés en `.AAD`).

### Langue / Language

L'interface est en **français** (langue d'origine) ou en **anglais** : menu
*Affichage → Langue* (*View → Language*). Le changement est immédiat et
mémorisé. En ligne de commande : `python run_app.py --lang en`.
Les traductions sont dans `assistant_artistique/i18n_en.py` (clé : texte
français, valeur : texte anglais ; `{}` = partie variable).

## Fichiers produits : le dossier du projet

On travaille toujours **dans un projet**. Au lancement, l'application demande
de **créer un nouveau projet** (un nom, et le dossier où le ranger :
`Documents/AAD2027` par défaut) ou d'**ouvrir un projet existant** (liste des
projets récents, ou *Ouvrir un projet…*). Sans choix, elle se ferme.

Créer le projet « Portrait » dans un dossier crée le sous-dossier `Portrait/`.
**Tout y est rangé** : le fichier projet, une **copie** des images, SVG et STL
que vous ouvrez (l'original n'est jamais modifié), et tous les SVG et GCODE
produits.

```
AAD2027/                              dossier choisi à la création
└── Portrait/                         le dossier du projet
    ├── Portrait.AAD              le fichier projet
    ├── photo.jpg                     copie de l'image ouverte
    ├── logo.svg, vase.stl            copies des SVG et STL ouverts
    ├── Portrait_vectorisation.svg    la dernière vectorisation : spirale, lignes,
    │                                 pointillisme ou contour (remplacée à chaque fois)
    ├── Portrait_creation.svg         la création (onglet Création)
    ├── Portrait_fusion.svg           l'assemblage (onglet Assemblage)
    ├── Portrait_hachures.svg         le SVG édité (onglet Édition SVG)
    ├── Portrait_stl.svg              l'objet 3D en lignes visibles (onglet STL)
    └── Portrait_*.gcode              les GCODE
```

Si un fichier du même nom existe déjà dans le projet (deux images `photo.jpg`
venant de dossiers différents), la copie est renommée `photo_2.jpg`.

**Cadre de la feuille.** Chaque SVG contient un rectangle placé
**exactement aux dimensions du format** : de (0, 0) à (largeur, hauteur) en mm,
par exemple 297 × 420 pour l'A3. Il porte l'identifiant `id="cadre"` et un trait
de 0,01 mm. Il sert de **repère pour centrer le dessin** dans le logiciel de
génération de GCODE et n'est pas destiné à être tracé : supprimez-le, ou
excluez-le du tracé, dans ce logiciel si besoin. Dans l'aperçu, il apparaît comme
un fin liseré bleu au bord de la feuille. La case *Tracer le cadre de la feuille*
(onglet *Projet*, bloc *Sortie*) l'enlève de tous les SVG, et `--no-frame` fait de même en
ligne de commande.

**Projet.** Les réglages et le travail en cours s'enregistrent dans le fichier
`.AAD` du dossier (onglet *Projet*, ⌘S) : voir [Projet et exports](#projet-et-exports).

Il n'y a plus de fichiers TXT de commandes pour le traceur. Le module
`plotter.py` reste dans le projet, au cas où.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

## Utilisation

```bash
python -m assistant_artistique                 # interface graphique
python -m assistant_artistique photo.jpg       # interface, avec l'image déjà ouverte
python -m assistant_artistique batch photo.jpg --paper A4 --wave_width 4 --rounding 80
                                               # sans interface : spirale + contour + fusion
```

Vous pouvez aussi glisser-déposer dans la fenêtre une image, un SVG (il s'ouvre
dans l'onglet *Édition SVG*), un STL (onglet *3D*) ou un projet `.AAD`.

Depuis l'interface, les fichiers sont enregistrés dans **le dossier du projet**
(voir [Fichiers produits](#fichiers-produits--le-dossier-du-projet)). Le bouton
**Afficher** (*Projet*) ouvre ce dossier dans le Finder. En mode `batch`,
ils vont dans `data/<nom de l'image>/`, ou dans le dossier donné avec `-o`.

```bash
python -m assistant_artistique batch photo.jpg --cutout ai --vector spiral --art flow --art-preset Vent --merge
python -m assistant_artistique batch photo.jpg --gcode --project portrait.AAD
                                               # enregistre aussi le projet, à rouvrir dans l'interface
```

## Application Mac (sans terminal)

### Fabriquer l'application

**Option 1 — sur un Mac** (une seule fois, ensuite le terminal n'est plus utile) :

```bash
cd assistant_artistique
bash packaging/build_macos.sh
```

Le script crée un environnement isolé, installe les dépendances et PyInstaller,
construit `dist/AAD2027.app`, la teste, puis produit
`dist/AAD2027-<version>-<arch>.dmg`.
L'application ne fonctionne que sur les Mac du **même type de processeur** que
celui qui l'a fabriquée : Apple Silicon (`arm64`) ou Intel (`x86_64`).

**Option 2 — sans Mac, avec GitHub** : dans le dépôt
[eatyone/AAD2027](https://github.com/eatyone/AAD2027), onglet *Actions* >
*Build apps* > *Run workflow*. GitHub fabrique **toutes les versions** (voir
ci-dessous) et les propose en téléchargement en bas de la page de l'exécution
(*Artifacts*). Si vous poussez un tag `v2027.1.0`, elles sont aussi publiées
dans une *Release*.

## Windows et Linux

Le même bouton *Build apps* (onglet *Actions* de GitHub) fabrique aussi :

| Système | Fichier | Installation |
|---|---|---|
| Windows 10/11 (64 bits) | `AAD2027-<version>-windows-x64-setup.exe` | double-clic : menu Démarrer, icône, fichiers `.AAD` associés (sans droits administrateur) |
| Windows (portable) | `AAD2027-<version>-windows-x64.zip` | dézipper, lancer `AAD2027\AAD2027.exe` |
| Linux (x86_64) | `AAD2027-<version>-linux-x86_64.tar.gz` | décompresser, `./install.sh` (menu des applications, commande `aad2027`, fichiers `.AAD`) |

Sur sa propre machine : `powershell -ExecutionPolicy Bypass -File
packaging\build_windows.ps1` (Windows, avec [Inno Setup
6](https://jrsoftware.org/isdl.php) pour l'installateur) ou `bash
packaging/build_linux.sh` (Linux). L'icône se régénère avec
`python packaging/make_icons.py`.

Windows n'étant pas signé, SmartScreen peut afficher « Windows a protégé votre
ordinateur » : *Informations complémentaires* > *Exécuter quand même*. Sous
Linux, si l'application ne s'ouvre pas (erreur « xcb ») :
`sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1`.

### Partager avec des amis

Envoyez le `.dmg` qui correspond à leur Mac. Pour savoir lequel : menu Pomme >
*À propos de ce Mac* > « Puce Apple M… » (arm64) ou « Processeur Intel » (x86_64).
Pour installer, ouvrir le `.dmg` et glisser AAD2027 sur le raccourci *Applications*.

L'application n'est pas signée par un compte développeur Apple. Au premier
lancement, macOS la bloque donc (« Apple ne peut pas vérifier… ») :

1. Double-cliquer sur AAD2027, puis cliquer sur *OK* dans le message de blocage.
2. Ouvrir *Réglages Système* > *Confidentialité et sécurité*, descendre jusqu'à
   « AAD2027 a été bloquée » et cliquer sur **Ouvrir quand même**.
3. Confirmer. Les lancements suivants se font normalement.

Pour supprimer ce message, il faut signer et « notariser » l'application avec un
compte Apple Developer, qui est payant. Le script et le workflow pourront être
complétés le jour venu.

On peut aussi ouvrir une image en la glissant sur l'icône de l'application.


## Interface

Une **barre d'onglets** en haut de la fenêtre donne accès aux huit étapes. On
clique sur un onglet, ou on utilise ⌘1 à ⌘8 (menu *Affichage*). Le panneau de
gauche montre les réglages de l'onglet choisi ; l'aperçu reste à droite.

1. **Projet** : le **projet** (son nom et son dossier ; *Enregistrer* ⌘S,
   *Enregistrer sous…* ⇧⌘S, *Ouvrir…* ⇧⌘O, *Nouveau…* ⌘N, *Afficher* ouvre le
   dossier dans le Finder), les **exports** (*Exporter les SVG…*, *Exporter les
   GCODE…*, *Exporter l'aperçu sous…* ⌥⌘S), la **sortie** (format du
   papier, épaisseur du trait, cadre), puis la **surface de travail du
   traceur**.
2. **Image** : *Ouvrir une image…* (⌘O), *Exporter l'image…*, **cadrage** (déplacer, agrandir,
   tourner, recadrer), **lumière** (luminosité, contraste, exposition),
   **détourage** (fond blanc), puis **filtre** (postérisation, flou,
   *Appliquer le filtre*, *Réinitialiser*).
3. **Vectorisation** : un menu **Type** choisit la vectorisation à régler —
   **contour des aplats**, **spirale**, **lignes**, **pointillisme**, **Sketch**,
   **lignes de flux** ou **mixer les vectorisations** ; seuls ses réglages sont
   affichés. Le stylo reste en haut, commun à toutes. Les vectorisations déjà
   calculées sont marquées ✓ dans le menu. Chaque style a un bouton
   **Surprise !** : des réglages tirés au hasard (dans des plages qui donnent de
   beaux résultats), aussitôt calculés ; les curseurs montrent les valeurs tirées.
4. **Création** : SVG artistiques génératifs, sans image.
5. **Assemblage** : réunir des calques en un seul dessin.
6. **Édition SVG** : ouvrir un SVG, le tourner et le redimensionner (à la souris
   ou au clavier), puis l'éditer en quatre modes : **hachures** de surfaces,
   **union** de formes, **ombre portée**, **bordure**.
7. **3D** : charger un objet 3D (STL, ou extrusion d'un SVG), l'orienter, le placer,
   et l'exporter en SVG avec ses seuls contours visibles.
8. **GCODE** : générer et prévisualiser le GCODE du traceur.

*Exporter l'aperçu sous…* enregistre ce qui est affiché sous le nom de votre
choix : le SVG pour un tracé, un PNG ou un JPEG pour l'image.
Les boutons inutilisables pour l'instant sont grisés, par exemple *Fusionner les
calques* tant qu'il manque la vectorisation ou la création.
Chaque réglage a une bulle d'aide qui apparaît au survol.

Le **panneau des outils est redimensionnable**. Faites glisser la séparation en
pointillés entre le panneau et l'aperçu, de 270 à 760 pixels. Les libellés des
réglages s'élargissent avec le panneau. La largeur est mémorisée d'une ouverture
à l'autre. Un double-clic sur la séparation, ou *Affichage > Largeur du panneau
par défaut*, revient à la largeur d'origine.

## Projet et exports

**Nouveau…** (⌘N) demande un nom et un dossier, puis crée le dossier du projet
(voir [Fichiers produits](#fichiers-produits--le-dossier-du-projet)).
**Enregistrer** (⌘S) met à jour le fichier `.AAD` du projet : l'image
ouverte et son cadrage, le détourage, le filtre, tous les réglages (image,
vectorisation, création, assemblage, hachures, STL, GCODE), les tracés déjà
calculés, le SVG ouvert dans l'*Édition SVG* avec sa rotation, sa taille, sa
sélection et ses hachures, et l'objet STL avec son orientation.

**Enregistrer sous…** (⇧⌘S) crée un **nouveau dossier de projet** (nom +
emplacement) : les sources y sont copiées et tous les SVG y sont réécrits ;
on continue ensuite dans ce nouveau projet. L'ancien dossier n'est pas touché.

*Ouvrir…* (⇧⌘O), un glisser-déposer ou un double-clic dans le Finder rouvre un
projet tel quel. Le projet suit son dossier : on peut **déplacer ou copier le
dossier entier** (ou l'envoyer à un ami), il se rouvre avec ses fichiers.
L'application demande s'il faut enregistrer avant d'ouvrir un autre projet,
d'en commencer un nouveau ou de quitter, quand les dernières modifications ne
sont pas enregistrées.

Le fichier `.AAD` est une archive zip (réglages en JSON, image en PNG,
tracés en tableaux numpy) ; son ouverture n'exécute aucun code. Il contient
aussi l'image et les SVG ouverts : un fichier `.AAD` seul, sorti de son
dossier, se rouvre encore.

**Exporter les SVG…** copie tous les SVG produits (vectorisation, création,
fusion, création après booléen, SVG édité) dans le dossier de votre choix, sous
leurs noms habituels. **Exporter les GCODE…** génère dans le dossier choisi le
GCODE de tous ces tracés, avec les réglages de l'onglet *GCODE* (le SVG édité
avec hachures garde ses deux passes et sa pause de changement de stylo). Les
fichiers du dossier du projet ne sont pas modifiés.

## Surface de travail du traceur (onglet Projet)

Un traceur ne peut pas forcément couvrir toute la feuille : par exemple, sur
du A3 (420 mm de long), un robot qui ne va pas au-delà de 390 mm. Les champs
**Largeur (X)** et **Longueur (Y)** du bloc *Surface de travail du traceur*
donnent la course maximale de chaque axe depuis l'origine de la machine
(0 : sans limite). La zone est calculée avec l'origine et le décalage de
l'onglet *GCODE* : avec l'origine en bas à gauche, une longueur de 390 mm sur
une feuille A3 portrait laisse hors de portée les 30 mm du haut de la feuille.

- Dans l'aperçu, la partie de la feuille hors de portée est **teintée de
  rouge**, et la limite est tracée en tirets rouges.
- Tous les placements automatiques restent **dans la zone** : image et
  vectorisations, création, SVG de l'Édition SVG (placement « ajusté »), objet
  STL. Changer la surface replace aussitôt les tracés déjà faits.
- Le **GCODE** signale les traits qui sortent malgré tout de la zone (un
  dessin agrandi ou déplacé à la main) : commentaire `ATTENTION` en tête du
  fichier et longueur hors zone dans le résumé (⚠).

Les valeurs sont mémorisées pour les prochains lancements et enregistrées dans
le projet.

## Saisir une valeur au clavier

Partout où il y a un curseur, un **double-clic sur la valeur** affichée à sa
droite permet de la taper au clavier : *Entrée* (ou un clic ailleurs) valide,
*Échap* annule. La virgule ou le point décimal conviennent, et l'unité peut
être tapée ou non (`2,5`, `2.5 mm`). La valeur est ramenée au cran le plus
proche du curseur, dans ses limites (taper 500 pour l'épaisseur donne 15 mm).
Les champs numériques (Largeur, Rotation, Position…) se tapent directement.

## Navigation dans l'aperçu

| Action                       | Souris                        | Touchpad du Mac                     |
|------------------------------|-------------------------------|-------------------------------------|
| Zoomer / dézoomer            | molette                       | pincer, ou ⌘ + glisser à deux doigts |
| Se déplacer                  | cliquer-glisser               | glisser à deux doigts               |
| Revenir à la feuille entière | double-clic                   | double-tape à deux doigts, ou ⌘0    |

Le zoom se centre sur le pointeur et va de 20 % à 6000 %. ⌘+ et ⌘- fonctionnent aussi.
## Épaisseur du trait

Le curseur **Épaisseur** (0,1 à 15 mm, dans *Projet > Sortie*) règle l'épaisseur du trait :

- dans l'**aperçu** : le trait est dessiné à son épaisseur réelle sur la feuille.
  On voit donc où les traits vont se toucher ou se fondre en aplat ;
- dans les **SVG** (`stroke-width`, en mm) : les fichiers déjà produits sont
  réécrits automatiquement quand on bouge le curseur.

Pour que l'interface reste fluide, l'aperçu du tracé est calculé en arrière-plan.
Pendant un zoom ou un déplacement, la dernière image calculée est agrandie ou
déplacée, puis l'image nette arrive dès que le geste s'arrête. Ce calcul prend
environ 0,2 s à 2,5 mm et jusqu'à 1,5 s à 15 mm sur un dessin chargé.

## Cadrage de l'image (onglet Image)

*Ouvrir une image…* (⌘O) se trouve en haut de l'onglet **Image** ; l'image est
copiée dans le dossier du projet. **Exporter l'image…** l'enregistre telle
qu'elle est à ce moment (cadrage, lumière, détourage ; filtrée si l'image
filtrée est affichée), en PNG ou en JPEG. Le bloc **Cadrage** la place sur la feuille,
à la souris (choisir un outil, puis glisser dans l'aperçu) ou au clavier :

| Outil / champ  | Effet                                                                 |
|----------------|-----------------------------------------------------------------------|
| **Déplacer**   | glisser l'image sur la feuille (⇧ : seulement horizontal ou vertical) |
| **Taille**     | glisser en s'éloignant / se rapprochant du centre ; champ *Taille* en % (100 % = l'image remplit la feuille, marges comprises) |
| **Rotation**   | glisser autour de l'image (⇧ : pas de 15°) ; champ *Rotation* en degrés, boutons ↺ 90° / ↻ 90° |
| **Recadrer**   | tracer le rectangle à garder ; on peut recadrer plusieurs fois        |
| *Centrer*      | remet l'image au centre                                               |
| *Sans recadrage* | retrouve l'image entière                                            |
| *Tout annuler* | rotation 0°, sans recadrage, 100 %, centrée                           |

Un second clic sur l'outil actif le désactive (on retrouve le zoom et le
déplacement de l'aperçu). La **taille et la position** ne font que replacer les
tracés déjà calculés : les SVG sont réécrits aussitôt. La **rotation et le
recadrage** changent l'image elle-même (ils partent toujours de l'original, sans
perte) : le filtre, le détourage et les vectorisations sont à refaire.

## Réglages de l'image

Dans *Image > Lumière*, trois curseurs modifient l'image importée avant tout
traitement (filtre, spirale, lignes, contour). L'aperçu se met à jour en direct :

- **Luminosité** (-100 à +100) : éclaircit ou assombrit uniformément ;
- **Contraste** (-100 à +100) : -100 donne un gris uniforme, +100 multiplie le contraste par 4 ;
- **Exposition** (-3 à +3 IL) : comme un temps de pose, calculé en lumière linéaire.
  +1 IL donne deux fois plus de lumière. Les ombres et les tons moyens bougent
  davantage que les blancs.

Ils sont appliqués dans cet ordre : exposition, puis contraste, puis luminosité.
**Réinitialiser** remet les trois curseurs à zéro et oublie le filtre.
Les zones devenues blanc pur ne sont pas tracées par la spirale ni par les lignes.

## Détourage (fond blanc)

Dans *Image > Détourage*, le bouton **Détourer** repère le ou les sujets
principaux et remplace le reste de l'image par du **blanc pur**. Tous les
traitements partent ensuite de cette image. Comme le blanc pur n'est jamais
tracé, la spirale, les lignes et le pointillisme ne dessinent que le sujet, et
le contour suit sa silhouette.

| Méthode | Quand l'utiliser |
|---------|------------------|
| **IA (sujet principal)** | par défaut. Un réseau U²-Net (modèle « silueta », 43 Mo, licence Apache 2.0) reconnaît personnes, animaux et objets, même sur un fond chargé. Il faut environ 1 à 2 s. |
| **GrabCut (fond uniforme)** | sans modèle à télécharger. Il marche bien si le fond est assez uniforme et si le sujet est à l'intérieur du **Cadre** (marge en %). Il se trompe sur les fonds chargés. |

Une fois le sujet trouvé, on peut affiner le résultat en direct, sans recalculer :

- **Seuil** : plus haut, seules les zones sûres restent ; plus bas, le sujet s'étend ;
- **Marge sujet** : élargit (+) ou resserre (−) le sujet, utile pour retirer un liseré de fond ;
- **Adoucir bord** : fondu entre le sujet et le blanc ;
- **Garder seulement le plus grand objet** et **Boucher les trous du sujet**.

La case **Fond blanc** active ou désactive le résultat à tout moment.
*Réinitialiser* la décoche, mais garde le détourage calculé.

**Le modèle IA** est cherché dans l'application, puis dans le dossier
utilisateur (`~/Library/Application Support/AAD2027/models` sur Mac). S'il est
absent, l'application propose de le télécharger une fois. Le script
`build_macos.sh` le télécharge et l'**embarque dans l'application**, qui
fonctionne donc ensuite sans connexion.

## Création (onglet 4)

La liste **Générateur** propose cinq familles de dessins génératifs. Chacune a
ses réglages, ses **modèles** et son bouton **Surprise !**. ◀ ▶ parcourent
l'historique de la séance, tous générateurs confondus. Aucune image n'est
nécessaire. L'aperçu suit chaque réglage en direct. Le fichier produit est
`<nom>_creation.svg`, au format de l'onglet *Projet*. Les
réglages, y compris le générateur utilisé, sont enregistrés dans le SVG et se
rechargent avec *Réglages d'un SVG…*.

| Générateur | Principe | Réglages principaux |
|------------|----------|---------------------|
| **Lignes radiales** | des polygones empilés, pilotés par des formules (voir ci-dessous) | formules, courbe, squircle, forme SVG personnalisée |
| **Spirographe** | une roue de rayon *r* roule dans (ou autour d') un anneau de rayon *R* ; le stylo est à la distance *d* du centre de la roue | R, r, d, roue extérieure, répétitions (rotation, variation de d, réduction) |
| **Figures de Lissajous** | x = sin(a·t + φ), y = sin(b·t) | fréquences a et b, déphasage, amortissement, répétitions déphasées (tissage), remplir la page |
| **Harmonographe** | deux pendules amortis par axe, comme les harmonographes du XIXᵉ siècle ; un léger désaccord des fréquences fait tourner la figure | 4 fréquences, 4 phases, amortissement, durée |
| **Champ de flux** | des lignes qui suivent un champ de directions tiré d'un bruit de Perlin, en gardant un écart minimal entre elles | échelle et détails du bruit, turbulence, orientation, nombre / longueur des lignes, écart minimal, départs au hasard ou en grille |

Les spirographes se referment exactement, après r / pgcd(R, r) tours, et
dessinent R / pgcd(R, r) boucles. Avec le champ de flux, l'**écart minimal**
empêche les lignes de se coller, ce qui donne le rendu « cheveux » ou
« topographie » typique des traceurs. À 0, elles peuvent se croiser.

### Lignes radiales

Cet onglet est inspiré de [Rad Lines](https://drawingbots.com/tools/rad-lines/)
(drawingbots.com). On empile **n formes**, des polygones ou des arcs. Pour chaque
forme n° *i*, quatre **formules** donnent sa taille, sa rotation et la position
de son centre. Aucune image n'est nécessaire. Le dessin utilise le format, la
marge et l'épaisseur du trait de l'onglet *Projet*.

**Modèles et hasard** : la liste *Modèle* propose douze points de départ
(Torsion, Organique, Spirale, Couronne, Coquillage, Escalier…). *Surprise !*
tire un dessin au hasard. ◀ et ▶ reviennent aux dessins précédents ou suivants
de la séance. Quand la création est affichée, **l'aperçu suit chaque réglage en direct**.

| Réglage | Effet |
|---------|-------|
| Quantité, Côtés | nombre de formes, nombre de sommets (3 = triangle, 60 ≈ cercle) |
| Forme de base | *Polygone* ou *SVG personnalisé* : le dessin chargé (*Charger un SVG…*) remplace le polygone ; il est centré, ramené à un rayon 1, puis agrandi par *Échelle + Rayon min*, tourné et placé par les formules |
| Courbe | lignes droites, courbe cardinale, B-spline (très douce), spline naturelle, escalier, **squircle** |
| Rayon coins, Lissage coins | squircle : part de chaque côté occupée par l'arrondi ; 0 % = arrondi en arc de cercle, 100 % = arrondi très progressif (comme les icônes d'iOS) |
| Arrondi | courbe cardinale : 1 = arrondi naturel, 0 = droit, valeur négative = boucles qui dépassent les sommets |
| Angle départ, Étendue | début et ouverture de chaque forme (360° = fermée, moins = arc) |
| Échelle, Rotation (°), Position X / Y | **formules** en fonction de *i* |
| Rayon min / max, Sommets aléatoires | rayon de base ; avec le hasard, chaque sommet tombe entre min et max |
| Déformation différente pour chaque forme | décoché : la même déformation pour toutes, et les formes s'emboîtent |
| Graine | même graine = même hasard = même dessin |
| Rogner au bord de la page | coupe exactement les traits qui sortent de la feuille |

**Formules.** La syntaxe est proche de celle de Rad Lines (mathjs) :

- variables : `i` (0 … n−1), `n` (quantité), `t` = i/(n−1) (de 0 à 1), `w` et `h`
  (taille de la page : 800 de large, même proportion que la feuille), `pi`, `e`, `tau`, `phi` ;
- fonctions : `sin cos tan asin acos atan atan2 sqrt abs pow exp log log10 log2
  floor ceil round min max sign`, `random()` (suit la graine), `random(a, b)`,
  `noise(x)` (bruit lisse, de −1 à 1) ;
- `^` pour la puissance ; la multiplication implicite marche aussi : `7i`, `30log(7i)`, `(i+1)(i+2)`.

Exemples : échelle `i*8+20`, rotation `10*sin(i/2)`, position
`w/2 + (10+4i)*cos(i/5)`. Une formule incorrecte s'encadre en rouge, et
l'explication s'affiche en haut de l'aperçu. Une forme dont la formule n'a pas
de valeur (par exemple `log(0)` pour i = 0) est simplement ignorée. Les formules
sont **vérifiées** avant d'être calculées : seuls les nombres, les variables et
les fonctions de la liste sont acceptés, donc aucun code arbitraire ne peut être exécuté.

**Retrouver un dessin.** Comme dans Rad Lines, les réglages sont enregistrés
dans le SVG (élément `<desc>`). Le bouton *Réglages d'un SVG…* les recharge
depuis un fichier créé par AAD2027.

## Placement de la création (onglet Création)

Après *Générer*, le bloc **Placement** permet de transformer la création sans
la régénérer. Elle est sélectionnée d'office (cadre orange dans l'aperçu) :

| Outil / champ | Effet |
|---------------|-------|
| **Déplacer** | glisser la création sur la feuille (⇧ : à l'horizontale ou à la verticale) ; *Centrer* la remet au centre |
| **Taille** | glisser en s'éloignant / se rapprochant du centre ; champ *Taille* en % (100 % = ajustée à la feuille) |
| **Rotation** | glisser autour du centre : rotation dans le plan, axe **Z** (⇧ : pas de 15°) ; champ *Rotation Z* |
| **Incliner** | glisser horizontalement : rotation autour de l'axe **Y** ; verticalement : autour de l'axe **X**. Le dessin bascule en 3D |
| *Rotation X / Y* | les mêmes angles au clavier |
| *Perspective* | avec une rotation X ou Y : 0 = vue lointaine (le dessin est seulement écrasé), 100 = vue très proche (le bord le plus proche s'agrandit, le plus lointain rapetisse) |
| *Réinitialiser* | taille 100 %, sans rotation, centrée |

Ce qui dépasse de la feuille est coupé. Le placement est enregistré dans le
SVG (élément `<desc>`) et dans le projet, et il est gardé quand on régénère
la création ou qu'on change de format.

## Assemblage (onglet 5)

Le bouton **Fusionner les calques** réunit les **calques cochés**, au moins
deux parmi :

| Calque | Contenu |
|--------|---------|
| Vectorisation | la dernière vectorisation calculée (l'onglet affiche laquelle) |
| Création | la création en cours |
| SVG édité | le document de l'onglet *Édition SVG* : un ou plusieurs SVG, placés, tournés, redimensionnés, avec leurs hachures, ombres, unions et bordure |

Les calques sont placés en millimètres sur la feuille, là où chacun serait
imprimé seul. Le SVG édité reste tel qu'on l'a placé dans son onglet : on
peut donc le positionner sur la photo ou à côté avant d'assembler. Il est gardé
quand on ouvre une autre image.

Fichiers enregistrés dans le dossier de l'image : `<nom>_fusion.svg`, et pour
chaque calque découpé par l'opération booléenne `<nom>_creation_apres_booleen.svg`
(toujours écrit quand la création fait partie de l'assemblage) ou
`<nom>_vectorisation_apres_booleen.svg`. Ils peuvent tous être convertis en
GCODE.

### Stylos (couleurs)

Chaque élément du dessin a son **stylo**, de **Stylo 1** à **Stylo 8**. Le
même réglage se retrouve partout où l'élément apparaît :

| Élément | Où le choisir | Par défaut |
|---------|---------------|------------|
| Vectorisation (et son mix) | onglets *Vectorisation* et *Assemblage* | Stylo 1 |
| Création | onglets *Création* et *Assemblage* | Stylo 1 |
| Contours des SVG (bordure comprise) | onglets *Édition SVG* et *Assemblage* | Stylo 2 |
| Hachures des formes et surfaces | onglets *Édition SVG* et *Assemblage* | Stylo 1 |
| Ombres (leurs contours) | onglets *Édition SVG* et *Assemblage* | Stylo 2 |
| Hachures des ombres | onglets *Édition SVG* et *Assemblage* | Stylo 1 |
| Objet 3D (lignes et remplissage) | onglet *3D* | Stylo 1 |
| Ombre de l'objet 3D (et ses hachures) | onglet *3D* | Stylo 1 |

Chaque stylo a sa couleur : 1 noir, 2 bleu, 3 rouge, 4 vert, 5 orange,
6 violet, 7 marron, 8 gris.

- **L'aperçu** montre chaque trait dans la couleur de son stylo ; changer un
  stylo recolore aussitôt l'aperçu.
- **Les SVG** sont écrits dans ces couleurs. Un SVG qui mélange plusieurs
  stylos (le SVG édité, la fusion) contient **un calque par stylo** (groupe
  nommé « Stylo n (couleur) », lisible comme calque par Inkscape).
- **Le GCODE** trace les stylos dans l'ordre (stylo 1, puis 2…), avec la pause
  de **changement de stylo** entre deux stylos ; un dessin d'un seul stylo
  n'a pas de pause. Par défaut, le SVG édité trace donc ses hachures (stylo
  1), puis ses contours (stylo 2), comme avant.

Changer un stylo réécrit les SVG concernés et refait la fusion.

### Reset de l'assemblage

**Reset** (à côté de *Fusionner les calques*) remet l'assemblage à zéro : la
fusion et les calques découpés sont oubliés, et les calques cochés, l'ordre,
l'opération, la marge, le bouchage, le masque et les stylos de l'assemblage
reviennent à leurs valeurs par défaut. Les fichiers déjà écrits dans le
dossier du projet ne sont pas effacés.

### Sans superposition : opération booléenne

Par défaut, les calques **ne se superposent jamais**. On calcule
l'« empreinte » des calques du dessus sur une carte fine de la feuille (environ
0,1 mm par point), puis on coupe les traits des calques du dessous qui y entrent.

L'**Ordre** dit qui passe devant, **du dessus vers le dessous** (par exemple
*SVG édité › Vectorisation › Création*). Le premier reste entier ; chacun des
suivants est découpé par tous ceux qui sont au-dessus de lui.

**Le SVG édité a la priorité** : quand il est coché, il est toujours au-dessus
et n'est jamais découpé ; ce sont la création et la vectorisation qui
s'effacent devant lui. La liste ne propose alors que l'ordre entre la création
et la vectorisation.

| Réglage | Effet |
|---------|-------|
| **Opération** | *Soustraire la zone* (par défaut) : on retire des calques du dessous toute la surface occupée par ceux du dessus, c'est-à-dire leurs traits plus les espaces entre eux plus petits que *Bouchage*, trous intérieurs compris. Une spirale devient ainsi un disque plein, un contour devient la silhouette, une forme du SVG devient pleine. Aucun chevauchement possible. *Soustraire les traits* : les calques du dessous s'arrêtent juste avant chaque trait, mais peuvent passer entre eux. *Aucune* : les calques se superposent. |
| **Ordre** | empilement, du dessus vers le dessous (voir plus haut), le SVG édité toujours en tête. Sans SVG, par défaut *Vectorisation › Création* : la création est découpée, comme avant. |
| **Marge** | écart minimal entre les deux encres, en plus de l'épaisseur du stylo (*Projet > Épaisseur*). Par défaut 1 mm. |
| **Bouchage** | mode zone : taille des espaces entre traits qui comptent dans la zone. Par défaut 3 mm. |
| **Toute la silhouette du sujet détouré** | mode zone, avec un fond détouré actif : pour les calques placés sous la vectorisation, tout le sujet compte dans la zone, même là où la vectorisation ne trace rien (les parties blanches, par exemple). |

Le calcul prend environ 1 s pour une feuille A3 chargée. Quand l'assemblage est
affiché, il est refait automatiquement à chaque changement de réglage.

### Masque de la création

Le **masque de la création** limite d'abord la création à une zone de la photo :

| Masque | Effet |
|--------|-------|
| Aucun | la création couvre toute la page |
| Dans l'image / Hors de l'image | à l'intérieur ou à l'extérieur du rectangle de la photo |
| Dans le sujet détouré | la création remplit le sujet, par exemple un champ de flux dans une silhouette |
| Autour du sujet détouré | la création remplit le fond et s'arrête au bord du sujet |

Les masques « sujet » utilisent le détourage de l'onglet *Image*. Les traits
sont coupés à 0,5 mm près. Changer de format refait l'assemblage avec les mêmes
calques et le même masque.

Quand le fond est détouré, le contour ne trace plus le bord de la zone blanche.
Ce bord dessinait sinon un cadre autour de l'image.

## Édition SVG (onglet 6)

Cet onglet ouvre **n'importe quel fichier SVG** et le **recentre** sur le
format choisi (A2 à A5). Le dessin est d'abord *ajusté à la feuille* (agrandi
ou réduit pour la remplir, marges comprises). Le SVG ouvert est copié dans le
dossier du projet, et le résultat y est enregistré sous
`<projet>_hachures.svg`, avec le cadre de la feuille. Il peut ensuite être converti en GCODE (case *SVG hachuré* de
l'onglet *GCODE*).

### Plusieurs SVG dans un même fichier

*Ouvrir un SVG…* commence un nouveau document. *Ajouter des SVG…* (choix
multiple possible) pose d'autres fichiers **sur la même feuille** : chacun est
un **objet** qu'on place, tourne et redimensionne indépendamment, et l'ensemble
est **enregistré dans un seul SVG** (concaténation), nommé d'après les fichiers
: `formes+coeur/formes+coeur_hachures.svg`. *Enregistrer sous…* l'enregistre
sous le nom de votre choix.

**Reprendre une vectorisation, une création ou une fusion** : les boutons
*Reprendre : Vectorisation / Création / Fusion* ajoutent au document le tracé
déjà calculé (la dernière vectorisation, la création en cours, la dernière
fusion), **à sa place exacte sur la feuille et à sa taille**. C'est un objet
comme un autre : on peut le déplacer, le tourner, le redimensionner, unir ses
formes, hachurer ses surfaces, lui donner une ombre, l'entourer d'une bordure.
Chaque cercle ou carré d'un pointillisme, chaque contour fermé d'une
vectorisation est une forme. L'original n'est pas modifié : c'est une copie.
Pour l'assembler ensuite, cochez *SVG édité* dans l'onglet *Assemblage* et
décochez le calque d'origine (vectorisation ou création), sinon il serait
présent deux fois.

La liste montre les SVG du document. Celui qui est choisi est l'**objet
actif** : c'est lui que modifient les champs Largeur, Hauteur, Rotation,
Position et les boutons *Ajuster*, *Taille d'origine*, *Centrer*. Avec les
outils *Déplacer*, *Rotation* ou *Taille*, appuyer sur un SVG dans l'aperçu le
choisit aussi (le plus petit, si plusieurs se chevauchent). *Retirer ce SVG*
l'enlève du document (il en reste toujours un).

Glisser-déposer : un SVG lâché sur la fenêtre pendant que l'onglet *Édition
SVG* montre un document y est **ajouté** ; ailleurs, il ouvre un nouveau
document. Plusieurs SVG lâchés ensemble forment un seul document.

Les quatre modes d'édition (plus bas) traitent l'ensemble comme un seul
dessin : on peut unir des formes venant de SVG différents (le résultat rejoint
le SVG de la première forme choisie), hachurer une surface fermée par deux SVG,
entourer le tout d'une bordure. Une surface hachurée suit le SVG sur lequel on
a cliqué quand on le déplace.

### Position, rotation et dimensions

**À la souris**, avec les boutons *Outil de la souris* :

| Outil | Glisser du bouton gauche dans l'aperçu |
|-------|-----------------------------------------|
| Sélection | (clic) choisir des surfaces ou des formes ; glisser déplace la vue |
| Déplacer | déplacer le SVG ; avec ⇧, seulement horizontalement ou verticalement |
| Rotation | tourner autour du centre du SVG ; avec ⇧, par pas de 15° |
| Taille | s'éloigner du centre agrandit, s'en rapprocher réduit |

Pendant le geste, un cadre orange entoure le SVG et affiche la position,
l'angle ou les dimensions ; le dessin et ses hachures suivent en direct. Au
relâchement, les surfaces sont recalculées. Le bouton du milieu, la molette et
le touchpad déplacent et zooment toujours la vue. Ces outils n'agissent que
dans cet onglet.

**Au clavier** : *Largeur* et *Hauteur* (dimensions **avant rotation**, en
mm), *Rotation* (en degrés, **sens horaire**), ↺ 90° / ↻ 90°, *Position X* et
*Position Y* (centre du SVG, en mm depuis le coin haut gauche de la feuille).
Avec *Conserver les proportions*, changer une dimension change l'autre, au
clavier comme à la souris (outil *Taille*) ; décochée, la largeur et la hauteur
sont indépendantes (le dessin est alors étiré).

*Ajuster* remplit à nouveau la feuille avec le SVG tourné et le recentre : il
reste ajusté si on le tourne ensuite. *Taille d'origine* reprend les
dimensions du fichier. *Centrer* le remet au milieu de la feuille. La position
est mémorisée par rapport au centre de la feuille : en changeant de format ou
d'orientation, le SVG garde le même écart au centre. L'information sous la
liste signale un SVG qui dépasse de la feuille.

Les déplacements, rotations et changements de taille s'annulent avec
*Annuler* (⌘Z), comme les autres modifications.

Les **hachures tournent avec le dessin** : un angle de 0° reste parallèle au
bas du SVG, quelle que soit sa rotation.

### Quatre modes d'édition

Les boutons *Mode d'édition* changent ce que fait un clic avec l'outil
*Sélection* :

| Mode | Le clic choisit | Action |
|------|-----------------|--------|
| **Hachures** | une **surface** (bleu) : toute zone fermée par des traits | remplir de hachures |
| **Union** | une **forme fermée** (orange) : un contour fermé du SVG | unir les formes choisies |
| **Ombre** | une **forme fermée** (orange) | ajouter une ombre portée |
| **Bordure** | (rien) | entourer tout le dessin d'une bordure |

Une *forme* est un tracé du SVG dont le début et la fin se rejoignent (à 0,3 mm
près), **ou une surface entièrement entourée de traits ouverts** : dans un dessin
au trait fait de segments (le SVG exporté par l'onglet *3D*, un croquis…),
chaque face délimitée par les traits est une forme. Un clic dans une zone où
des formes se superposent choisit la plus petite ; un clic sur le contour
lui-même fonctionne aussi. Un trait qui n'entoure rien n'est pas une forme. La
sélection des formes est commune aux modes Union et Ombre.

**Trous** : un contour fermé à l'intérieur d'une forme en est un **trou**
(règle pair-impair des SVG). Choisir un mot comme *Maniak* choisit les
lettres, **sans** l'intérieur des A ni l'espace fermé entre deux lettres ; un
clic dans un trou le choisit seul, un contour dans un trou redevient une forme
pleine. Un nouveau clic sur une forme choisie la retire de la sélection.
*Tout* choisit toutes les formes pleines (sans les trous), *Aucune* vide la
sélection. L'union et l'ombre respectent les trous : l'ombre d'un mot passe
aussi dans ses trous.

**Annuler** (⌘Z, menu *Édition*) revient en arrière d'une modification :
ajout ou retrait d'un SVG, déplacement, rotation, taille, union, ombre,
bordure, hachures (40 étapes).

### Union

*Unir la sélection* fusionne les formes choisies en une seule : les morceaux
de contour qui se croisent à l'intérieur sont **supprimés**, il ne reste que le
contour extérieur (et le bord des trous éventuels). Des formes choisies qui ne
se touchent pas restent séparées. Une seule forme dont le contour se croise
lui-même est nettoyée de la même façon. La forme obtenue reste sélectionnée ;
si une des formes avait une ombre, la forme unie la reprend. Le calcul est
vectoriel (bibliothèque shapely) : le contour est exact, sans escalier. Pour
des faces d'un dessin au trait, l'union efface les traits qui les séparent
(par exemple deux faces d'un objet STL qui n'en font plus qu'une).

### Ombre portée

*Ajouter l'ombre* dessine pour les formes choisies **le contour de la forme
décalé**, sans la partie cachée derrière la forme : une ombre en contour, comme
une forme posée sur le papier.

| Réglage | Effet |
|---------|-------|
| Distance | décalage de l'ombre sur la feuille, de 0,1 à 30 mm |
| Orientation | direction de l'ombre : 0° vers la droite, 90° vers le bas, 180° vers la gauche, 270° vers le haut |

Des formes choisies ensemble partagent une ombre (celle de leur réunion).
Quand les formes choisies ont déjà une ombre, les curseurs la **modifient en
direct** ; cliquer sur une forme qui a une ombre remet les curseurs sur ses
réglages. *Retirer l'ombre* l'enlève. L'ombre garde sa direction et sa distance
sur la feuille quand on tourne ou redimensionne le dessin.

**Hachures de l'ombre** : *Hachurer l'ombre* remplit l'ombre des formes
choisies avec les réglages du mode *Hachures* (écart, angle, marge,
croisillons) ; *Vider* les enlève. Les hachures suivent l'ombre quand on change
sa distance ou son orientation, sont tracées avec le premier stylo dans le
GCODE (avant la pause de changement de stylo), et sont gardées dans le projet.
On peut aussi hachurer une ombre surface par surface en mode *Hachures*.

**Hachures des formes** : *Hachurer les formes* remplit l'intérieur des formes
choisies (sans leurs trous) avec les mêmes réglages ; *Vider* les enlève. C'est
la même chose que cliquer leurs surfaces en mode *Hachures*, mais en
choisissant des formes : pratique pour hachurer les faces d'un objet exporté
de l'onglet *3D*.

### Bordure

*Ajouter la bordure* trace un contour **tout autour du dessin** (traits, ombres
comprises), à la **distance** choisie, de 0 à 100 mm (mesurée d'axe à axe :
entre le milieu des traits).

| Forme | Bordure |
|-------|---------|
| Rectangle | cadre droit autour du dessin |
| Rectangle arrondi | idem, coins arrondis (*Rayon des coins*, jusqu'à 50 mm) |
| Contour du dessin | suit la silhouette du dessin à distance constante, comme la découpe d'un autocollant ; des parties éloignées du dessin peuvent avoir chacune leur contour |

Une bordure en place se met à jour **en direct** quand on change la forme ou les
curseurs (une seule étape d'annulation). Elle reste droite sur la feuille quand
on tourne le dessin. Avec *Ajuster*, le SVG est réduit pour que
la bordure tienne dans les marges ; avec une taille choisie, l'information du
SVG signale si la bordure dépasse de la feuille. L'espace entre le dessin et la
bordure est une surface : en mode *Hachures*, on peut le remplir. Pour border
une vectorisation ou une création, ouvrez son SVG dans cet onglet.

### Surfaces et hachures

**Sélection à la souris** : un **clic** dans l'aperçu sélectionne la surface
située sous le pointeur, qui s'affiche en bleu. Un second clic la retire.
Avec l'outil *Sélection*, *glisser* déplace la vue, et le zoom reste disponible. Une *surface*,
c'est toute zone fermée par les traits du dessin : l'intérieur d'une forme,
l'intersection de deux formes, un anneau (son trou est une autre surface), etc.
Les surfaces sont repérées sur une carte fine de la feuille, à environ 0,1 mm
près. Cela fonctionne même quand les traits se croisent. Si un contour n'est
pas tout à fait fermé, le curseur **Interstices** comble les petits espaces
entre les traits. Un trait ouvert ne délimite pas de surface à lui seul.

**Hachures**, réglables pour chaque groupe de surfaces :

| Réglage | Effet |
|---------|-------|
| Écart | distance entre deux hachures. Proche de l'épaisseur du stylo, on obtient un aplat |
| Angle | orientation des hachures |
| Croisillons | second passage à +90° |
| Marge au bord | espace laissé entre les hachures et les traits, en plus de la demi-épaisseur du stylo |
| Relier les hachures | les hachures sont tracées en zigzag quand le raccord reste dans la surface : beaucoup moins de levers de stylo, environ 5 à 10 fois moins sur un triangle |

**GCODE en deux stylos** : le GCODE d'un SVG hachuré trace **d'abord toutes
les hachures**, avec le premier stylo. Le stylo est ensuite levé, la tête
revient à l'origine (ou reste sur place) et le programme **s'arrête** avec `M0`
pour changer de stylo. On reprend avec *Cycle Start*, ou la commande `~`, dans
le logiciel d'envoi. Viennent ensuite **tous les contours**, avec le second
stylo. Chaque passe est optimisée séparément. Ces réglages sont dans l'onglet
*GCODE*, bloc *Changement de stylo*. L'aperçu du GCODE montre la 1re passe en bleu, la
2e en noir, et indique à quel moment arrive le changement de stylo.

*Hachurer la sélection* remplit les surfaces sélectionnées et remplace leur
remplissage précédent. *Retirer* enlève leurs hachures. On peut ainsi combiner
plusieurs réglages dans un même dessin, par exemple des hachures à 45° ici et
des croisillons serrés là. La sélection et les remplissages sont mémorisés dans
les coordonnées du SVG d'origine. Ils restent donc en place quand on change de
format, de taille, de rotation ou d'épaisseur de stylo.

### Hachures en flux (guides)

Pour un rendu plus vivant que des hachures droites, les hachures peuvent
**suivre des courbes directrices** que l'on dessine soi-même (mode
*Hachures*, bloc *Hachures en flux*) :

1. Cliquer sur **Guide** (outil de la souris), puis tracer, dans l'aperçu,
   une ou plusieurs courbes à l'intérieur des surfaces, de deux façons :
   - **en segments** (pratique au touchpad) : un clic par point ; une ligne
     pointillée suit la souris jusqu'au prochain point. **Double-clic**,
     **Entrée** ou *Terminer le guide* pour finir, **Échap** pour annuler,
     **⌫** pour retirer le dernier point ;
   - **à main levée** : glisser du bouton gauche.

   Le tracé est **lissé en spline**, puis, avec *Centrer dans la forme*
   (coché par défaut), **ramené au milieu entre les deux bords** de la forme
   qu'il traverse (sa ligne médiane) : il suffit de cliquer grossièrement le
   long d'un trait de lettre ou d'une branche, même près d'un bord ou un peu
   à côté. Les points tombés hors de la forme y sont ramenés. Chaque guide
   s'affiche en violet, avec une flèche au bout. *Annuler le dernier* retire
   le dernier guide, *Effacer* les retire tous.
2. Revenir à l'outil **Sélection** et choisir les surfaces à remplir.
3. Choisir la **Direction** : *En travers des guides* (chaque hachure coupe
   les guides à angle droit, comme des côtes perpendiculaires à une
   colonne vertébrale) ou *Le long des guides* (les hachures épousent les
   guides, comme un courant).
4. **Remplir en flux**. L'*Écart* et la *Marge au bord* sont ceux des
   hachures ordinaires ; l'angle et les croisillons ne s'appliquent pas.

**Trait continu** : avec *Relier les hachures* (coché par défaut), les
hachures voisines sont reliées bout à bout par de petits raccords arrondis
qui restent dans la surface : le remplissage devient un trait presque
continu et fluide (quelques traits au lieu de centaines), que le traceur
dessine sans lever le stylo.

Avec plusieurs guides, la direction se mélange en douceur de l'un à l'autre :
les hachures se courbent, s'évasent et se resserrent. L'écart entre deux
hachures reste à peu près constant (lignes de courant régulièrement espacées :
une ligne s'arrête quand elle s'approche trop d'une autre, de nouvelles lignes
démarrent là où il reste de la place). Ne sont utilisés que les guides qui
passent dans les surfaces choisies (à défaut, tous les guides en attente) ;
ils sont alors rattachés au remplissage et restent affichés. Les guides et
les hachures en flux suivent le SVG quand on le déplace, le tourne ou le
redimensionne, sont gardés dans le projet, et sont tracés avec le premier
stylo dans le GCODE, comme les autres hachures. *Retirer* les enlève.

Le calcul prend de l'ordre d'une seconde pour une surface moyenne, et
jusqu'à une dizaine de secondes pour une feuille A3 entière à 1 mm d'écart.

### Gouttes d'eau

Le mode **Gouttes** fait couler des gouttes des contours, pour un effet
« peinture qui coule » :

1. Outil **Sélection** : choisir les formes (orange) ; *Tout* / *Aucune*.
2. Régler le **Nombre** de gouttes par forme, leur **Longueur min** et **max**
   (chaque goutte est tirée au hasard entre les deux, du contour au bas de la
   goutte), leur **Taille** (diamètre, ± 20 % au hasard) et le **Côté** :
   - *À l'extérieur* : les gouttes pendent sous les bords tournés vers le bas
     de la feuille ;
   - *À l'intérieur* : elles coulent dans la forme depuis les bords tournés
     vers le haut (et ne dépassent pas le bas de la forme).
3. **Ajouter les gouttes** (remplace les gouttes de ces formes) ; **Nouveau
   tirage** : d'autres positions et longueurs au hasard.

**Gravité** : les gouttes coulent toujours tout droit vers le bas de la
feuille, et ne partent que d'un bord d'où elles peuvent descendre (tourné vers
le bas pour une goutte extérieure, vers le haut pour une goutte intérieure),
à distance des coins. Elles s'arrêtent avant de toucher une autre partie de
la forme (ou le bas de la forme, à l'intérieur).

**Tout en courbes** : une goutte est une coulure en « taille de guêpe » qui
finit par une goutte ronde ; elle se raccorde au contour par un arrondi qui
épouse sa pente. Le contour des gouttes ne contient pas de segment droit.

**Tailles différentes** : dans un même tirage, chaque goutte a sa propre
longueur (entre *Longueur min* et *max*) et sa propre largeur (de 55 % à
145 % de la *Taille*), réparties pour qu'il n'y en ait pas deux pareilles.

**Partie intégrante du contour** : la forme et ses gouttes ne font qu'un. Le
bout de contour recouvert par une goutte est effacé, et la forme avec ses
gouttes (ajoutées à l'extérieur, creusées à l'intérieur) est celle qu'utilisent
l'**ombre** (elle suit les gouttes), la sélection, les **hachures** des formes
et l'**union** : unir une forme grave ses gouttes dans son nouveau contour
(elles ne sont plus déplaçables ensuite).

L'outil **Déplacer les gouttes** permet de saisir une goutte (ou le point d'où
elle part) et de la faire glisser **le long de son contour** ; sur un bord
d'où elle ne pourrait que remonter, elle s'arrête au bord valable le plus
proche. *Retirer* enlève les gouttes des formes choisies, ⌘Z annule.

Les gouttes suivent la forme quand on déplace, tourne ou redimensionne le
SVG, sont tracées avec le stylo des contours et sont gardées dans le projet.

### Reset

**Reset** (sous la liste des SVG) vide entièrement l'Édition SVG : SVG
ouverts, sélections, hachures, ombres, guides, bordure et historique
d'annulation. Une confirmation est demandée. Les fichiers déjà enregistrés
dans le dossier du projet ne sont pas effacés.

Le projet `.AAD` garde tous les SVG du document avec leur position,
rotation et taille, les formes modifiées par union, les ombres, la bordure,
les guides, les hachures en flux et les deux sélections.

## 3D (onglet 7)

L'onglet **3D** (anciennement *STL*) transforme un objet 3D (fichier `.stl`, binaire ou texte) en
dessin au trait, **comme vu de loin** (projection orthographique) : seuls les
contours visibles sont gardés, les faces de l'objet cachant les arêtes situées
derrière elles.

1. **Ouvrir un STL…** (ou glisser le fichier dans la fenêtre). Il est copié
   dans le projet.
2. **Orienter** : glisser horizontalement fait tourner l'objet autour de la
   verticale, verticalement le fait basculer. Les boutons *Face*, *Dessus*,
   *Droite* et *Iso* (trois quarts, vue par défaut) donnent les vues classiques,
   et les champs *Rotation X / Y / Z* les angles exacts (l'axe Z du STL est
   l'axe vertical de l'objet).
3. **Placer** : outils *Déplacer* et *Taille* à la souris, ou champ *Largeur*
   en mm ; *Ajuster* remplit la feuille (marges comprises), *Centrer* recentre.
4. **Arêtes vives** : sont dessinés le contour apparent de l'objet, les bords
   libres d'une surface ouverte, et les arêtes où deux facettes font un angle
   plus grand que ce réglage (30° par défaut : les arêtes d'un cube oui, les
   facettes d'une sphère non). À 0, toutes les arêtes des facettes visibles.
5. **Remplissage des faces** et **Ombre** (facultatifs, voir plus bas).
6. **Exporter en SVG** : écrit `<projet>_stl.svg` avec l'orientation et le
   placement choisis. Il peut ensuite être converti en GCODE, assemblé, ou
   repris dans l'*Édition SVG* (hachures, ombre…).
   **Envoyer vers l'Édition SVG** fait les deux d'un coup : il exporte le SVG
   et l'ouvre dans l'onglet *Édition SVG* (qui s'affiche), où chaque face de
   l'objet est une forme à ombrer, unir ou hachurer. Si l'Édition SVG contient
   déjà un document, une confirmation est demandée avant de le remplacer.

### Ombre de l'objet

Comme dans l'*Édition SVG*, l'objet peut porter une **ombre** sur la feuille
(bloc *Ombre*) : sa silhouette, décalée, dessinée derrière lui.

| Réglage | Effet |
|---------|-------|
| **Ombre portée** | active l'ombre |
| **Distance** | décalage de l'ombre (mm) |
| **Direction** | 0° : vers la droite, 90° : vers le bas, 180° : vers la gauche, 270° : vers le haut |
| **Hachurer l'ombre** | remplit l'ombre de hachures, avec leur **Écart** et leur **Angle** |

Seule la partie de l'ombre qui dépasse de l'objet est tracée (l'objet cache
le reste) ; on la voit aussi à travers un trou de l'objet. Elle suit
l'orientation, la taille et la place de l'objet, fait partie du SVG exporté
(et du GCODE), et a son propre stylo (*Stylos > Ombre*). Elle n'est **pas**
dans le fichier STL de l'extrusion (*Exporter en STL…*), qui reste l'objet seul.

### Remplissage des faces (rendu code-barre)

*Remplir les faces visibles* ajoute des traits parallèles dans les faces que
l'on voit de l'objet (celui d'un STL comme celui d'une extrusion de SVG) :

| Réglage | Effet |
|---------|-------|
| **Faces** | *Dessus* : les faces tournées vers le haut de l'objet (le dessus d'une extrusion) ; *Côtés* : toutes les autres ; *Toutes* |
| **Angle** | orientation des traits sur la feuille (0° : horizontaux, 90° : verticaux) |
| **Densité** | écart moyen entre deux traits, en mm (plus petit = plus dense) |
| **Aléa** | 0 % : écart régulier ; plus haut, des traits se serrent et d'autres s'écartent, comme un **code-barre** (même densité moyenne) |
| *Nouveau tirage* | une autre répartition aléatoire |

Les faces sont les surfaces entourées par les lignes visibles : chacune est
reconnue (dessus ou côté) d'après la facette de l'objet vue à cet endroit. Le
remplissage s'arrête à 0,3 mm des bords, est recalculé à chaque changement
d'orientation ou de place, et fait partie du SVG exporté (et donc du GCODE).

### Extruder un SVG

**Importer un SVG à extruder…** (ou glisser un SVG dans la fenêtre quand
l'onglet *3D* est affiché) transforme un dessin en objet 3D : le dessin est
posé à plat, à sa taille réelle en mm, et monté en relief. L'objet se manipule
ensuite exactement comme un STL (orientation, taille, place, arêtes vives,
*Exporter en SVG*). Le SVG est copié dans le projet et l'objet obtenu y est
écrit en `<nom du svg>_extrusion.stl`.

- Les **formes fermées** deviennent des volumes, avec la règle « pair-impair »
  d'un SVG rempli : une forme dans une forme fait un trou (le creux d'un A,
  d'un O), une forme dans un trou redevient pleine.
- Les **tracés ouverts** deviennent des parois minces (des rubans).

Réglages du bloc **Extrusion du SVG** (visible quand l'objet vient d'un SVG) :

| Réglage                    | Effet                                                       |
|----------------------------|-------------------------------------------------------------|
| **Épaisseur**              | hauteur du relief, en mm (à l'échelle du SVG)               |
| **Chanfrein**              | le bord supérieur est biseauté sur cette distance ; 0 : bords droits. Ignoré pour une forme trop fine pour être rétrécie |
| **Formes fermées pleines** | décoché : seules les parois sont extrudées, sans dessus ni dessous |

Changer un réglage recalcule l'objet en gardant son orientation et sa place.

**Exporter en STL…** enregistre l'objet extrudé en fichier STL (binaire, en mm :
un SVG de 120 mm de large donne une pièce de 120 mm), pour l'imprimer en 3D ou
l'ouvrir dans un autre logiciel. Par défaut, le fichier va dans le dossier du
projet sous le nom `<projet>_<svg>_extrusion.stl`.

Pendant un glissé, l'aperçu montre toutes les arêtes (fil de fer, immédiat) ;
au relâchement, les lignes cachées sont retirées (environ une seconde pour
80 000 facettes). Les lignes cachées sont calculées avec un tampon de
profondeur à 5 pixels par mm : les détails plus fins qu'environ 0,2 mm peuvent
être approximatifs. Limite : quand deux volumes s'interpénètrent, leur courbe
d'intersection n'est pas dessinée (sauf si le maillage la contient comme arête).

## GCODE pour le traceur (onglet 8)

L'onglet *GCODE* produit le GCODE du traceur : une carte **CNC Shield V3** avec le
firmware **GRBL Servo**, dont l'axe Z est un servomoteur.

**Machine**

| Réglage | Par défaut | Rôle |
|---------|-----------|------|
| Vitesse tracé | 2000 mm/min | vitesse stylo baissé, de 500 à 5000 |
| Vitesse à vide | 4000 mm/min | vitesse des déplacements stylo levé, de 500 à 5000 (en `G1 F…`, pas en `G0`) |
| Pause stylo | 150 ms | `G4` après chaque mouvement du stylo, pour laisser au servo le temps de bouger |
| Stylo baissé / levé | `M3 S500` / `M5` | commandes du servo (modifiables) |
| Origine | bas gauche, Y vers le haut | où est le zéro de la machine : bas gauche, haut gauche ou centre de la feuille |
| Décalage X / Y | 0 mm | position de la feuille par rapport au zéro de la machine |
| Changement de stylo | activé | SVG hachuré : hachures, pause `M0`, puis contours |
| Position | tête ramenée à l'origine | où attend la tête pendant le changement de stylo |

Les réglages de la machine sont mémorisés d'une séance à l'autre.

**Tracé « on path »** : le stylo suit exactement les traits, sans décalage. Le
cadre de repère des SVG n'est **jamais tracé**.

**Optimisation des déplacements à vide** (*Ordre : Poussée*, par défaut) :

1. Les traits sont nettoyés : points doublés retirés, points inutiles supprimés
   avec un écart toléré de 0,02 mm (*Simplification*).
2. **Plus proche voisin** : depuis la position du stylo, on va au trait le plus
   proche, en le prenant dans le sens le plus court. Un trait fermé (cercle,
   contour) commence au point le plus proche du stylo.
3. **2-opt** : on inverse des séquences de traits tant que cela raccourcit les
   trajets à vide (4 s au maximum).
4. Les traits bout à bout sont **enchaînés sans lever le stylo**.

Sur nos essais, les déplacements à vide baissent de 55 à 95 % par rapport à
l'ordre du dessin. Par exemple, un champ de flux passe de 74 m à 3,8 m à vide,
et sa durée estimée de 35 à 18 minutes.

**Fichiers** : *Générer le GCODE* écrit un `.gcode` **à côté de chaque SVG
coché**, dans le dossier de l'image : `<nom>_vectorisation.gcode`,
`<nom>_creation.gcode`, `<nom>_fusion.gcode`,
`<nom>_creation_apres_booleen.gcode`. Un SVG qui ne contient aucun trait est
ignoré. *Depuis un SVG…* convertit n'importe quel fichier SVG, et le `.gcode`
est écrit à côté de lui. Après la génération, l'onglet affiche pour chaque
fichier le nombre de traits et de levers de stylo, les distances tracée et à
vide, le gain et une durée estimée. L'aperçu montre les **déplacements à vide en
pointillés rouges** (case *Afficher les déplacements à vide*). L'aperçu du
GCODE et ses déplacements à vide ne s'affichent que dans l'onglet *GCODE* :
dans les autres onglets, on retrouve le dessin de l'onglet, même si le calcul
s'est terminé après qu'on a changé d'onglet ; en revenant dans l'onglet
*GCODE*, on retrouve son aperçu.

Structure du fichier :

```
G21 ; millimètres
G90 ; coordonnées absolues
M5 ; stylo levé
G4 P0.15
G1 X26.639 Y33.703 F4000     ← déplacement à vide
M3 S500                      ← stylo baissé
G4 P0.15
G1 X30.756 Y33.146 F2000     ← tracé
G1 X34.893 Y32.763
…
M5                           ← stylo levé
G4 P0.15
…
G1 X0 Y0 F4000 ; retour à l'origine
M5
```

**Prévisualisation du GCODE** : après la génération, le GCODE de la fusion (ou
du tracé affiché) s'ouvre automatiquement dans l'aperçu. Le **fichier lui-même
est relu**, tel que la machine l'exécutera, ce qui en fait aussi une vérification :

- les tracés sont en noir, à l'épaisseur du stylo quand on zoome, et les
  **déplacements à vide** en pointillés rouges (case à cocher) ;
- la liste **Fichier** passe d'un GCODE à l'autre. *Ouvrir un GCODE…*
  prévisualise n'importe quel fichier (`.gcode`, `.nc`, `.ngc`…) ;
- **▶ Lecture** simule le tracé, accéléré ×10 à ×1000 par rapport à la durée
  estimée. Le curseur **Progression** permet d'aller à n'importe quel moment.
  On voit alors le temps écoulé sur le temps total, le nombre de mouvements et
  la position du stylo : point bleu stylo baissé, point rouge stylo levé ;
- le message en haut de l'aperçu résume le fichier relu : lignes, mouvements,
  levers de stylo, distances, durée, et les lignes non reconnues s'il y en a.

Le format de la feuille, l'origine et le décalage sont lus dans l'en-tête des
fichiers d'AAD2027. Pour un autre fichier, les réglages de l'onglet sont
utilisés. Le zoom et le déplacement fonctionnent aussi pendant la prévisualisation.

En ligne de commande :
`batch photo.jpg --vector outline --art flow --merge --gcode --speed 2500`.

## Format de sortie

La liste **Format** (A5, A4, A3, A2), dans *Projet > Sortie*, fixe la taille du dessin.

**Portrait ou paysage** : les boutons *Portrait* / *Paysage* (dans *Projet >
Sortie* et au-dessus de l'aperçu, synchronisés) ou ⌘L (*Affichage > Basculer
portrait / paysage*) tournent la feuille. Tout suit : vectorisations, création
(régénérée aux nouvelles proportions), assemblage, SVG édité (recentré), GCODE
et fichiers déjà produits, qui sont réécrits. **L'image suit la feuille**,
comme à l'ouverture : sur une feuille portrait, une photo paysage est tournée
d'un quart de tour (comportement de la version Processing) ; sur une feuille
paysage, c'est une photo portrait qui est tournée. Basculer avec une image
ouverte la tourne si besoin, avec le filtre, le détourage et les vectorisations
déjà calculées, qui restent superposés à l'image ; revenir à l'orientation de
départ redonne exactement les mêmes tracés. En ligne de commande : `--landscape`.
L'image est agrandie au maximum sur la feuille, avec 10 mm de marge
(`margin_mm`), puis centrée. L'aperçu montre la feuille à l'échelle.

- **SVG** : le document a la taille de la feuille, par exemple
  `width="210mm" height="297mm"`. Les coordonnées sont en mm et le trait fait
  0,3 mm (`PEN_WIDTH_MM`).
- Changer de format réécrit les fichiers déjà produits sans recalculer les tracés.
- Les réglages en pixels (Écart, Amplitude, Simplification…) restent liés à l'image.
  Ils sont donc proportionnels au format : une spirale en A2 a des spires deux
  fois plus espacées qu'en A4.

## Mixer les vectorisations (onglet Vectorisation)

Chaque vectorisation calculée (contour, spirale, lignes, pointillisme) est
gardée, même quand on en calcule une autre. Le bloc **Mixer les
vectorisations** les réunit en une seule, sur le principe de l'Assemblage :

1. Cocher au moins deux vectorisations déjà calculées (les autres sont
   marquées « pas encore calculé ») ;
2. **Glisser** les lignes de la liste pour choisir l'**ordre**, du dessus
   vers le dessous : celle du dessus reste entière, chacune des suivantes est
   découpée par celles qui sont au-dessus ;
3. choisir l'**Opération** (soustraire la zone, soustraire les traits, ou
   superposer) et la **Marge** entre deux vectorisations ;
4. **Mixer**.

Le mix devient la vectorisation courante (`<projet>_vectorisation.svg`) : il
sert à l'Assemblage, à l'Édition SVG et au GCODE comme n'importe quelle
vectorisation. Une nouvelle vectorisation le remplace à son tour, mais les
vectorisations gardées restent disponibles pour un autre mix. Elles sont
enregistrées dans le projet ; un changement de l'image (rotation,
recadrage, nouvelle photo) les efface.

## Contour des aplats (bouton Tracer le contour)

Les contours des zones de l'image postérisée (réglages *Postérisation* et
*Flou*). **Simplification** espace les points du contour (0 = un point par
pixel) : le trait devient une suite de segments droits. **Adoucissement**
(0 à 100 %) arrondit ensuite ces segments : le contour est lissé le long du
trait (moyenne glissante d'une largeur proportionnelle à la longueur des
segments), les contours fermés restent fermés et les extrémités des traits
ouverts ne bougent pas. À 0 %, le tracé est inchangé ; vers 100 %, les coins
deviennent des courbes très douces. Des points sont ajoutés dans les courbes,
puis les points inutiles retirés.

## Forme des vagues de la spirale

Il y a quatre curseurs. À leur valeur par défaut, la spirale est identique à celle d'origine.

| Curseur      | Effet                                                                                   |
|--------------|-----------------------------------------------------------------------------------------|
| Largeur vagues | élargit les vagues (×1 à ×20). L'écart entre les spires ne change pas, mais l'image est échantillonnée moins souvent |
| Lissage      | lisse l'amplitude le long de la spirale (flou gaussien de 0 à 30 px). La hauteur des vagues varie sans à-coups |
| Aplatissement | atténue la hauteur des vagues (0 à 100 %). À 100 %, c'est une spirale lisse. Même effet que baisser Amplitude, mais réglable plus finement |
| Arrondi      | arrondit les pointes, des dents de scie (0 %) à la sinusoïde (100 %). Peu visible sans élargir les vagues : il vaut mieux l'associer à Largeur vagues ≥ 3 |

Avec Arrondi, des points sont ajoutés entre les sommets (au plus 16, environ
tous les 1,5 px). Les fichiers sont donc plus lourds.

## Lignes (bouton Lignes)

Le principe est le même que la spirale, mais les vagues suivent des droites
parallèles au lieu d'une spirale. Lines utilise les mêmes curseurs que la spirale :

- **Écart** : distance entre deux lignes ;
- **Amplitude**, **Largeur vagues**, **Lissage**, **Aplatissement**, **Arrondi** et
  **Simplification** : même effet que pour la spirale ;
- **Angle (lignes)** (0 à 180°) : 0° donne des lignes horizontales, 90° des lignes
  verticales, en sens inverse des aiguilles d'une montre.

Les lignes sont tracées en aller-retour pour limiter les déplacements à vide du
stylo. Lignes utilise l'image filtrée si *Appliquer le filtre* a été utilisé, comme la spirale,
mais ne l'oublie pas ensuite.

Pour réunir des tracés, voir l'onglet *Assemblage* plus bas.

## Sketch (onglet Vectorisation)

Inspiré du *Sketch Lines PFM* de DrawingBotV3 (réécrit, aucun code repris) :

1. On part du point le plus sombre restant de l'image.
2. On essaie **Angle tests** segments autour de ce point (longueur tirée entre
   **Segment min** et **Segment max**) et on garde celui qui traverse le plus de
   noir (+ bonus **Contours** pour les bords nets, + bonus **Tout droit**).
   Le premier segment d'un trait part entre **Départ min** et **Départ max** ;
   ensuite chaque segment ne tourne pas plus que **Virage max**.
3. Dans les tons plus clairs que le seuil **Hachures**, les traits deviennent des
   hachures parallèles (direction de départ, virage limité à **Virage hachures**) :
   c'est ce qui donne l'aspect « crayon à papier ».
4. Sous chaque segment, l'image est éclaircie de **Effacement** sur une largeur
   proportionnelle au stylo (**Largeur effacée**) : le trait « consomme » l'encre.
5. Le trait continue tant qu'il trouve du sombre (**Écart toléré**) et qu'il ne
   dépasse pas **Trait max** ; sinon on lève le stylo et on repart du plus sombre.
6. On s'arrête quand la **Densité** voulue est atteinte, ou à **Vecteurs max**
   segments (0 : sans limite).

Boutons : **Surprise !** tire un style au hasard (hachures, crayon libre,
géométrique, griffonné, tendu) et calcule ; **Réinitialiser** remet les réglages
par défaut ; **Nouveau tirage** relance avec une autre graine.
Astuce : Départ −180° → 180°, Virage 360° et Hachures 0 % donnent un trait libre ;
3, 4 ou 6 Angle tests donnent des motifs triangles, carrés ou hexagones.

### Zones de détail (net / flou) — toutes les vectorisations

Comme une photo portrait nette sur fond flou : en haut de l'onglet
Vectorisation, entourez une ou plusieurs zones (**Ellipse** : glisser ;
**Lasso** : contour à main levée ; **Sujet détouré** : le détourage de l'onglet
Image). Les zones s'affichent en orange et valent pour tous les styles (sauf
le Mix).

**Réglages de : Zone de détail / Hors des zones** — les curseurs de chaque
style règlent soit l'intérieur des zones, soit l'extérieur (bandeau orange).
Hors des zones, les valeurs partent de réglages plus grossiers (vagues ×3,
image floutée, segments longs, écarts larges…). Les curseurs grisés sont
communs aux deux, car ils ne peuvent pas changer d'une zone à l'autre :

| Style | Réglés séparément | Communs |
|---|---|---|
| Contour | simplification, adoucissement, flou | (coupure nette à la zone) |
| Spirale, Lignes | amplitude, largeur des vagues, lissage, aplatissement, arrondi, flou | écart, angle, simplification |
| Pointillisme | points, itérations, gamma, tailles, rotation, hachures | méthode, rendu, remplissage |
| Sketch | tous les réglages de traits, de direction et de hachures | vecteurs max |
| Lignes de flux | tous | — |

**Fondu** (jusqu'à 200 mm) : largeur de la transition, où les deux réglages se
mêlent progressivement. **Surprise !** en mode « Hors des zones » ne tire que
l'extérieur. Tout est enregistré avec le projet ; ouvrir une autre image efface
les zones.

### Mixer en mosaïque

Dans « Mixer les vectorisations », le menu **Mode** propose **Superposer
(couches)** (comme avant) ou **Mosaïque** : la zone de l'image est découpée en
rectangles (**Éléments** : 1 à 30), de **Tailles** égales (même surface) ou au
hasard (grands et petits mélangés). Chaque rectangle reçoit, au hasard, une des
vectorisations cochées et calculées (chacune au moins une fois s'il y a assez
de rectangles). **Espacement** laisse du blanc entre les rectangles, **Tracer
le bord des rectangles** les encadre. **Mixer** garde le même tirage (on peut
changer le nombre ou l'espacement), **Nouveau tirage** en propose un autre.

**Rotation** (± 0 à 30°) : chaque rectangle tourne au hasard de quelques degrés,
comme des photos posées en vrac ; ceux qui débordent passent par-dessus leurs
voisins (rien n'est tracé en double). **À la souris** : glissez sur un rectangle
pour le tourner autour de son centre (contour orange pendant le geste) ; il
passe alors au-dessus des autres. Mixer garde ces rotations tant que le tirage,
le nombre et les tailles ne changent pas ; **Annuler les rotations à la souris**
les retire.

## Lignes de flux (onglet Vectorisation)

1. Un **champ de directions** est calculé par tenseur de structure : les lignes
   suivent les contours et les dégradés de l'image (**Contours**), et la
   **Direction** de repli dans les aplats. **Lissage** adoucit ce champ.
2. L'écart entre lignes varie de **Écart min** (noir) à **Écart max** (clair),
   avec une courbe **Contraste** ; au-delà de **Blanc**, rien n'est tracé.
3. Les lignes sont semées en partant du plus sombre et poussées dans les deux sens
   (méthode Jobard–Lefer) : une ligne s'arrête dès qu'elle s'approche trop d'une
   autre, donc elles ne se touchent jamais.
4. Les lignes plus courtes que **Longueur min** sont supprimées ; **Longueur max**
   les coupe si besoin.

Sketch et Lignes de flux se mixent avec les autres vectorisations (bloc Mix) et
utilisent le stylo de la vectorisation. En ligne de commande :
`--vector sketch` ou `--vector streamlines`.

## Pointillisme : LBG, trait continu (TSP), Voronoï et Delaunay

**Méthode** de placement des points :
- **LBG** (Linde-Buzo-Gray, Deussen et al. 2017), par défaut : chaque point
  « porte » la même quantité d'encre. À chaque passe, une cellule de Voronoï
  trop chargée est coupée en deux points, une trop légère perd le sien, les
  autres vont au centre de gravité. Le nombre de points se stabilise autour
  de **Points** ; la répartition est plus régulière (dégradés plus doux, sans
  grappes ni trous) qu'avec Lloyd.
- **Lloyd** : la méthode d'origine (chaque point au centre de sa cellule).

**Rendu**, à partir des mêmes points :
- **Cercles, carrés, triangles** : une forme par point (comme avant).
- **Trait continu (TSP)** : un seul trait passe par tous les points, sans
  lever le stylo (problème du voyageur de commerce : arêtes gloutonnes puis
  2-opt et Or-opt, à quelques % du plus court). **Arrondi** adoucit les angles.
  Montez le nombre de points (10 000 et plus) pour bien voir l'image.
- **Voronoï (arêtes)** : les frontières entre points, chaque arête une fois.
- **Cellules de Voronoï** : chaque cellule séparée de sa voisine (**Retrait**) ;
  **Longueur max** ignore les grandes cellules du clair.
- **Triangulation (Delaunay)** : les triangles entre points voisins ;
  **Longueur max** retire les longues arêtes (le clair reste vide).

## Pointillisme adaptatif (bouton Pointillisme)

Le pointillisme utilise la méthode *weighted Voronoi stippling* (Secord, 2002) :

1. Les points sont semés au hasard, plus nombreux là où l'image est sombre.
2. La **relaxation de Lloyd pondérée** déplace chaque point vers le centre de
   gravité, pondéré par les tons, de sa zone. Les points s'espacent alors
   régulièrement tout en suivant l'image.
3. Chaque point devient une **forme**, cercle, carré ou triangle, qui grandit
   dans les zones sombres.

| Réglage               | Effet                                                              |
|-----------------------|--------------------------------------------------------------------|
| Forme                 | ● cercles, ■ carrés ou ▲ triangles                                 |
| Points                | nombre de formes (200 à 30 000)                                    |
| Itérations            | passes de répartition (0 = semis brut, 20 = régulier)              |
| Gamma                 | > 1 vide les gris moyens, < 1 les remplit                          |
| Taille min / max      | rayon dans les zones claires / sombres, **en mm sur la feuille**   |
| Rotation              | orientation des carrés et triangles (0° : carré à plat, triangle pointe en haut) |
| Rotation aléatoire    | une orientation au hasard pour chaque forme (reproductible)        |
| Formes sans contact   | réduit les formes trop proches, en tenant compte de l'épaisseur du trait |
| Remplissage           | *Vides* (contour seul) ou *Hachurés*                               |
| Écart / angle hachures | distance entre hachures (mm) et orientation                        |

Les carrés et les triangles sont **inscrits dans le cercle** du point. Tailles
et espacements restent donc identiques, et deux formes ne se touchent jamais,
quelle que soit leur rotation. Un carré couvre 64 % de la surface du cercle et
un triangle 41 %. À réglages égaux, l'image paraît donc plus claire avec ces
formes : augmentez *Taille max* pour compenser.

Les hachures restent à l'intérieur de la forme et sont reliées au contour en
zigzag. Chaque forme est donc tracée d'un seul trait, sans lever le stylo.
Les formes sont tracées par bandes en aller-retour pour limiter les trajets à vide.
Pour obtenir des **formes pleines**, réglez l'écart des hachures à peu près égal à
l'épaisseur du stylo.

Le pointillisme part de l'image en niveaux de gris, après les réglages de
lumière et le détourage, sans postérisation, pour garder des tons continus. Si *Appliquer le
filtre* a été utilisé, il part de l'image filtrée. Le résultat est reproductible :
les mêmes réglages donnent les mêmes points.

## Organisation

| Module                  | Rôle                                                        | Origine Processing                        |
|-------------------------|-------------------------------------------------------------|-------------------------------------------|
| `config.py`             | constantes, réglages des curseurs, paramètres du traceur    | variables globales                        |
| `imaging.py`            | chargement, rotation, redimensionnement, flou/gris/postérisation | `fileSelected`, `redim`, `filtrage`   |
| `spiral.py`             | spirale « norvégienne »                                     | `spiral.pde`                              |
| `lines.py`              | lignes parallèles ondulées orientables                      | nouveau                                   |
| `art.py`                | création : lignes radiales, formules sûres, courbes, squircle, forme SVG | nouveau (d'après Rad Lines)   |
| `generators.py`         | spirographe, Lissajous, harmonographe, champ de flux ; registre des générateurs | nouveau                  |
| `gcode.py`              | GCODE GRBL Servo : nettoyage, ordre optimisé (plus proche voisin + 2-opt), écriture | nouveau |
| `svgedit.py`            | Édition SVG : placement, rotation, dimensions, surfaces, hachures, union, ombre, annulation | nouveau |
| `project.py`            | fichier projet `.AAD` (enregistrer / rouvrir)           | nouveau                                   |
| `i18n.py`, `i18n_en.py` | langue de l'interface (français / anglais) et traductions | nouveau |
| `stl3d.py`              | lecture STL, extrusion de SVG, orientation, projection, lignes cachées (tampon de profondeur), remplissage, ombre | nouveau |
| `boolean.py`            | assemblage sans superposition : empreinte (traits / zone), découpe | nouveau                         |
| `cutout.py`             | détourage : U²-Net (onnxruntime) ou GrabCut, finition du masque | nouveau                              |
| `stipple.py`            | pointillisme adaptatif (Voronoï pondéré, cercles / carrés / triangles, hachures) | nouveau                                   |
| `tracing.py`            | séparations de couleurs et détection de contours (OpenCV)   | `vect2.pde`, `BLOBables.pde`              |
| `layout.py`             | mise en page sur la feuille (A5..A2, marges, px → mm)       | nouveau                                   |
| `geometry.py`           | rééchantillonnage des tracés (curseurs Simplification), adoucissement | `Geo.pde` (Geomerative)              |
| `flowhatch.py`          | hachures en flux guidées par des splines (lignes de courant espacées) | nouveau                             |
| `svg_io.py`             | écriture SVG, lecture de SVG externes                       | `SVG.pde`, `GeoLoad.pde`                  |
| `plotter.py`            | export des commandes du traceur (plus utilisé)              | `ExportQueue.pde`                         |
| `pipeline.py`           | `Session` : l'enchaînement des opérations, sans interface   | sketch principal                          |
| `run_app.py`, `packaging/` | lanceur, recette PyInstaller, script de construction Mac | nouveau                                   |
| `gui.py`                | interface PySide6                                           | ControlP5, SDrop                          |

Les tracés restent en mémoire (listes de tableaux numpy `(N, 2)`). Le SVG est
seulement un fichier de sortie : l'original écrivait un SVG puis le relisait avec
Geomerative à chaque étape.

Lancer les tests : `python -m pytest`.

## Différences avec la version Processing

Le comportement est le même. Les changements suivants sont volontaires :

1. **Glisser-déposer** : l'original ne chargeait pas les images portrait déposées
   (`charge()` ne mettait `imageImg` à jour que pour les images paysage). Une image
   déposée se charge maintenant comme avec Open.
2. **Contours** : l'original sautait le premier point de chaque contour et ne le
   fermait pas. Les contours sont maintenant complets et fermés, et les
   polylignes vides ne sont plus écrites.
3. **Découpage à 1000 sommets** : l'original laissait un petit trou à chaque
   découpage. Le point de jonction est maintenant répété. Le découpage ne concerne
   plus que le SVG : le fichier TXT ne lève plus le stylo à ces endroits.
4. **`abs()` sur les coordonnées supprimé** : il retournait en miroir les rares
   points négatifs au bord de la spirale.
5. **Curseurs** : Blur affichait 1 et le Simplify de la spirale affichait 5, mais
   les deux valaient en réalité 0 (`setBroadcast(false)`). Ils affichent maintenant
   leur vraie valeur, 0.
6. **Rayon de départ de la spirale** : il vaut toujours `Distance / 2`. Avant, ce
   n'était le cas qu'à partir de la deuxième spirale.
7. **Rotation des images paysage** : l'image n'est plus enregistrée puis relue en
   JPEG. Il n'y a donc plus d'artefacts de compression.
8. **En-tête SVG** : `width="1600 px"` (invalide) devient `width="1600px"`.
9. **Bibliothèques** : la détection de blobs (diewald_CV_kit) est remplacée par
   OpenCV et le rééchantillonnage de Geomerative a été réécrit. Les résultats sont
   très proches, mais pas identiques au pixel près.
10. **Interface** : les calculs tournent en arrière-plan, donc la fenêtre ne gèle
    plus. La fenêtre est redimensionnable et l'image et les tracés partagent le
    même cadre de 900×900.

Les particularités suivantes sont conservées telles quelles. Elles sont à revoir
lors des améliorations :

- Le contour n'utilise pas le résultat de « Appliquer le filtre » : il refiltre l'image avec
  les valeurs Blur/Posterize.
- Après une spirale, le filtre est oublié.
- Sans filtre, la spirale utilise l'image postérisée à 32 niveaux.
- L'import de SVG externe (`GeoLoad`, `fileSelected2`) existe dans `Session.import_svg`.
  Il n'a pas de bouton, car ses boutons étaient commentés dans l'original.
  Le bouton Rotate, également commenté, n'avait pas de fonction associée.
