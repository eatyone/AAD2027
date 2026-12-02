"""Traduction anglaise de l'interface (clé : texte français d'origine).

Les clés avec {} sont des modèles : {} = partie variable, dans l'ordre
(ou {0}, {1}… pour changer l'ordre en anglais)."""
# flake8: noqa

EN = {
    '\nChangement de stylo n° {} à {} ({})':
        '\nPen change no. {} at {} ({})',
    '\nCouleurs : bleu = 1er stylo (hachures), noir = 2e stylo (contours)':
        '\nColours: blue = 1st pen (hatching), black = 2nd pen (outlines)',
    '   (dessin {} × {} mm)':
        '   (drawing {} × {} mm)',
    '  — pas encore calculé':
        '  — not computed yet',
    ' (contour à main levée).':
        ' (freehand outline).',
    ' (ellipse).':
        ' (ellipse).',
    ' ; {} zone{} de détail (fondu {} mm), ailleurs {}':
        ' ; {} detail zone{} (blend {} mm), elsewhere {}',
    ' et ':
        ' and ',
    ' et recentré dans la forme':
        ' and re-centered in the shape',
    ' mm':
        ' mm',
    ' par forme':
        ' per shape',
    ' Plusieurs zones possibles.':
        ' Several zones possible.',
    ' px':
        ' px',
    ' · bordure':
        ' · border',
    ' · exporté : {}':
        ' · exported: {}',
    ' · ombre {} mm à {}°':
        ' · shadow {} mm at {}°',
    ' · remplissage {} : {}°, écart {} mm, aléa {} %':
        ' · fill {}: {}°, spacing {} mm, randomness {} %',
    ' · {} avec ombre':
        ' · {} with shadow',
    ' · {} facettes.':
        ' · {} facets.',
    ' · {} forme(s) avec ombre':
        ' · {} shape(s) with shadow',
    ' · {} ligne(s) ignorée(s)':
        ' · {} line(s) ignored',
    ' · {} surface(s) en flux':
        ' · {} surface(s) with flow',
    ' · ⚠ dépasse de la feuille : {}':
        ' · ⚠ goes beyond the sheet: {}',
    ' · ⚠ la bordure dépasse de la feuille':
        ' · ⚠ the border goes beyond the sheet',
    '+{}autres':
        '+{}others',
    ', chanfrein {} mm':
        ', chamfer {} mm',
    ', hachurée (écart {} mm)':
        ', hatched (spacing {} mm)',
    ', parois seules':
        ', walls only',
    ', rotation ±{}°':
        ', rotation ±{}°',
    ', {} tournée(s) à la main':
        ', {} turned by hand',
    '-100 : gris uniforme · +100 : contraste ×4.':
        '-100: uniform grey · +100: contrast ×4.',
    "0 % : écart régulier. Plus haut : des traits se serrent, d'autres s'écartent, comme un code-barre.":
        '0 %: regular spacing. Higher: some lines bunch up, others spread out, like a barcode.',
    '0 forme sélectionnée':
        '0 shapes selected',
    '0 guide en attente':
        '0 guides pending',
    '0 surface sélectionnée':
        '0 surfaces selected',
    '0° : vers la droite, 90° : vers le bas, 180° : vers la gauche, 270° : vers le haut.':
        '0°: to the right, 90°: down, 180°: to the left, 270°: up.',
    '3 = triangles … une valeur élevée donne presque un cercle.':
        '3 = triangles … a high value gives almost a circle.',
    '360° : forme fermée. Moins : arc ouvert.':
        '360°: closed shape. Less: open arc.',
    '3D':
        '3D',
    'AAD2027 — Assistant Artistique Digital':
        'AAD2027 — Digital Art Assistant',
    'AAD2027 — Enregistrer le projet sous':
        'AAD2027 — Save the project as',
    'AAD2027 — Projet':
        'AAD2027 — Project',
    'AAD2027 — {}':
        'AAD2027 — {}',
    'Activer / désactiver le fond blanc sans recalculer.':
        'Turn the white background on / off without recomputing.',
    'Adoucir bord':
        'Soften edge',
    'Adoucissement':
        'Smoothing',
    "Adoucit l'image avant la postérisation.":
        'Softens the image before posterisation.',
    'Affichage':
        'View',
    'Afficher':
        'Show',
    'Afficher les déplacements à vide (en rouge)':
        'Show pen-up moves (in red)',
    'Afficher les fichiers':
        'Show the files',
    'Agrandit / réduit le SVG actif (tourné) pour remplir la feuille, marges comprises, et le recentre. Reste ajusté si on le tourne.':
        'Enlarges / shrinks the active (rotated) SVG to fill the sheet, margins included, and re-centers it. Stays fitted when rotated.',
    'Ajout de SVG':
        'Adding SVGs',
    'Ajoute au document la vectorisation, la création ou la fusion déjà calculées, à leur place sur la feuille, pour les modifier ici.':
        'Adds the already computed vectorisation, creation or merge to the document, in place on the sheet, to edit them here.',
    'Ajoute la bordure (ou la remplace).':
        'Adds the border (or replaces it).',
    "Ajoute la {} au document de l'Édition SVG, à sa place sur la feuille : on peut ensuite la déplacer, l'unir, la hachurer, lui donner une ombre ou une bordure.":
        'Adds the {} to the SVG Editing document, in place on the sheet: you can then move it, join it, hatch it, give it a shadow or a border.',
    "Ajoute un contour tout autour du dessin, à la distance choisie (d'axe à axe). L'espace entre le dessin et la bordure est une surface : on peut le hachurer (mode Hachures).":
        'Adds an outline all around the drawing, at the chosen distance (center to center). The space between the drawing and the border is a surface: it can be hatched (Hatching mode).',
    'Ajoute un ou plusieurs SVG au document ouvert, sur la même feuille. Tous sont enregistrés ensemble dans un seul SVG.':
        'Adds one or more SVGs to the open document, on the same sheet. They are all saved together in a single SVG.',
    'Ajoute un rectangle exactement aux dimensions du format (A2…A5) dans tous les SVG : repère pour centrer le dessin dans le logiciel de GCODE (id="cadre", trait de 0,01 mm, non destiné à être tracé).':
        'Adds a rectangle exactly the size of the format (A2…A5) to every SVG: a guide to center the drawing in the GCODE software (id="cadre", 0.01 mm line, not meant to be plotted).',
    'Ajouter des SVG…':
        'Add SVGs…',
    "Ajouter l'ombre":
        'Add the shadow',
    'Ajouter la bordure':
        'Add the border',
    'Ajouter les gouttes':
        'Add the drops',
    'Ajouter une bordure tout autour du dessin.':
        'Add a border all around the drawing.',
    'Ajuster':
        'Fit',
    'Ajuster à la feuille (marges)':
        'Fit to the sheet (margins)',
    'Aléa':
        'Randomness',
    'Amortissement':
        'Damping',
    'Amplifie les changements de direction.':
        'Amplifies the changes of direction.',
    'Amplitude':
        'Amplitude',
    'amplitude {}, vagues ×{}, flou {} mm':
        'amplitude {}, waves ×{}, blur {} mm',
    'Angle':
        'Angle',
    'Angle (lignes)':
        'Angle (lines)',
    "Angle des hachures de l'ombre (0° : horizontales).":
        "Angle of the shadow's hatching (0°: horizontal).",
    'Angle départ':
        'Start angle',
    'Angle hachures':
        'Hatch angle',
    'Angle tests':
        'Angle tests',
    'Anneau (R)':
        'Ring (R)',
    'Annulation':
        'Undo',
    'Annule la dernière modification du SVG : union, ombre, hachures (⌘Z).':
        'Undoes the last change to the SVG: union, shadow, hatching (⌘Z).',
    'Annuler':
        'Undo',
    'Annuler la dernière':
        'Undo the last one',
    'Annuler la dernière modification du SVG':
        'Undo the last change to the SVG',
    'Annuler le dernier':
        'Undo the last one',
    'Annuler les rotations à la souris':
        'Undo the mouse rotations',
    'Aperçu':
        'Preview',
    'Aplatissement':
        'Flattening',
    'Appliquer le filtre':
        'Apply the filter',
    'Arrondi':
        'Rounding',
    'Arrondi des coins du rectangle arrondi.':
        "Rounding of the rounded rectangle's corners.",
    'Arrondit le contour simplifié, qui sinon reste fait de segments droits : 0 % = segments, 100 % = courbes très douces.':
        'Rounds the simplified outline, which otherwise stays made of straight segments: 0 % = segments, 100 % = very soft curves.',
    'Arrondit les angles du trait continu (coupe des coins).':
        'Rounds the corners of the continuous line (corner cutting).',
    'Arêtes vives':
        'Sharp edges',
    'Assemblage':
        'Assembly',
    'Assemblage remis à zéro.':
        'Assembly reset.',
    "Attirance des contours nets de l'image (détection de Canny) : garde plus de détails.":
        "Attraction to the image's sharp edges (Canny detection): keeps more detail.",
    'Atténue les vagues ; 100 % = trait lisse.':
        'Damps the waves; 100 % = smooth line.',
    'Au hasard':
        'Random',
    'Au moins une goutte.':
        'At least one drop.',
    'Au-delà de cette luminosité, aucune ligne (le blanc reste blanc).':
        'Above this brightness, no lines (white stays white).',
    'Aucun (toute la page)':
        'None (whole page)',
    'Aucun guide.':
        'No guide.',
    'Aucun objet.':
        'No object.',
    'Aucun SVG ouvert.':
        'No SVG open.',
    "Aucun SVG à exporter : générez d'abord un tracé.":
        'No SVG to export: generate a drawing first.',
    'Aucun tracé dans {}.':
        'No path in {}.',
    'Aucun tracé trouvé dans ce SVG.':
        'No path found in this SVG.',
    'Aucun tracé trouvé dans {}.':
        'No path found in {}.',
    "Aucun tracé à convertir : générez d'abord un tracé.":
        'No drawing to convert: generate a drawing first.',
    "Aucun tracé à convertir : générez d'abord une vectorisation, une création ou un assemblage.":
        'No drawing to convert: generate a vectorisation, a creation or an assembly first.',
    'Aucune':
        'None',
    'Aucune (superposer)':
        'None (overlay)',
    'Aucune forme chargée.':
        'No shape loaded.',
    'Aucune forme fermée ici (seuls les contours fermés sont des formes).':
        'No closed shape here (only closed outlines are shapes).',
    "Aucune forme personnalisée : chargez d'abord un SVG.":
        'No custom shape: load an SVG first.',
    'Aucune goutte ici : cliquez sur une goutte ou près de son départ.':
        'No drop here: click on a drop or near its start.',
    "Aucune goutte n'a pu être placée sur ces formes.":
        'No drop could be placed on these shapes.',
    'Aucune image chargée.':
        'No image loaded.',
    'Aucune ligne visible avec ces réglages.':
        'No visible line with these settings.',
    "Aucune zone : toute l'image avec les mêmes réglages.":
        'No zone: the whole image with the same settings.',
    'Autour du sujet détouré':
        'Around the cut-out subject',
    'Autre répartition aléatoire des traits.':
        'Another random spread of the lines.',
    'Autre tirage aléatoire avec les mêmes réglages.':
        'Another random draw with the same settings.',
    'Autres positions et longueurs au hasard.':
        'Other random positions and lengths.',
    'Autres rectangles et autre répartition des vectorisations.':
        'Other rectangles and another spread of the vectorisations.',
    'Avancement du tracé (en temps).':
        'Progress of the plot (in time).',
    'Avec Déplacer, Rotation ou Taille, le bouton du milieu, le touchpad et la molette déplacent / zooment toujours la vue.':
        'With Move, Rotation or Size, the middle button, the touchpad and the wheel always move / zoom the view.',
    'Avec une rotation X ou Y : 0 = vue lointaine (lignes parallèles), 100 = vue très proche (fuyantes marquées).':
        'With an X or Y rotation: 0 = distant view (parallel lines), 100 = very close view (strong vanishing lines).',
    'Avec « Sommets aléatoires » : chaque sommet entre rayon min et max.':
        'With “Random vertices”: each vertex between min and max radius.',
    'B-spline (très douce)':
        'B-spline (very soft)',
    'Balancement':
        'Swing',
    "Bascule vers l'avant / l'arrière (-90° : vue de face).":
        'Tips forwards / backwards (-90°: front view).',
    "Bascule vers l'avant / l'arrière (3D).":
        'Tips forwards / backwards (3D).',
    'Basculer portrait / paysage':
        'Switch portrait / landscape',
    'Bienvenue dans AAD2027':
        'Welcome to AAD2027',
    'Blanc':
        'White',
    'Blob dérivant':
        'Drifting blob',
    'Bordure':
        'Border',
    'Bordure autour du dessin':
        'Border around the drawing',
    'Bordure laissée vide.':
        'Border left empty.',
    'Bouchage':
        'Gap filling',
    'Boucher les trous du sujet':
        'Fill holes in the subject',
    'Cadrage':
        'Framing',
    "Cadrage de l'image":
        'Image framing',
    'Cadre':
        'Frame',
    'Calcule le Sketch (quelques secondes).':
        'Computes the Sketch (a few seconds).',
    'Calcule les lignes de flux (quelques secondes).':
        'Computes the flow lines (a few seconds).',
    'Calcule les points puis le rendu choisi.':
        'Computes the points, then the chosen rendering.',
    "Calculez d'abord : ":
        'Compute first: ',
    "Calque d'assemblage inconnu.":
        'Unknown assembly layer.',
    'Calques à assembler':
        'Layers to assemble',
    'carrés':
        'squares',
    "Ce masque a besoin d'un détourage : cliquez d'abord sur « Détourer » (onglet Image).":
        'This mask needs a cut-out: click “Cut out” first (Image tab).',
    "Ce masque a besoin d'une image ouverte.":
        'This mask needs an open image.',
    'Ce SVG ne contient aucun tracé.':
        'This SVG contains no path.',
    'Ce SVG ne contient pas de réglages de création AAD2027.':
        "This SVG doesn't contain AAD2027 creation settings.",
    'Cellules':
        'Cells',
    'cellules de Voronoï':
        'Voronoi cells',
    'Centre de la forme n° i (h/2 = milieu de la page).':
        'Center of shape no. i (h/2 = middle of the page).',
    'Centre de la forme n° i (w/2 = milieu de la page).':
        'Center of shape no. i (w/2 = middle of the page).',
    'Centrer':
        'Center',
    'Centrer dans la forme':
        'Center in the shape',
    'Ces formes sont trop petites pour être hachurées.':
        'These shapes are too small to be hatched.',
    'Champ':
        'Field',
    'Champ de flux':
        'Flow field',
    'Chanfrein':
        'Chamfer',
    'Chanfrein du bord supérieur : le dessus est rétréci de cette distance et relié au bas par une pente. 0 : bords droits. Ignoré là où la forme est trop fine.':
        'Chamfer of the top edge: the top is shrunk by this distance and joined to the bottom by a slope. 0: straight edges. Ignored where the shape is too thin.',
    "Changement de direction maximal d'un segment au suivant (360° : libre). Petit = coups de crayon tendus.":
        'Maximum change of direction from one segment to the next (360°: free). Small = taut pencil strokes.',
    'Changement de stylo (SVG hachuré)':
        'Pen change (hatched SVG)',
    'Changer la largeur change aussi la hauteur (et inversement), à la souris comme au clavier.':
        'Changing the width also changes the height (and vice versa), with the mouse as with the keyboard.',
    'changer sa taille.':
        'change its size.',
    'Chaque forme reçoit une orientation au hasard (toujours la même pour les mêmes réglages).':
        'Each shape gets a random orientation (always the same for the same settings).',
    'Chaque ligne part de son point de départ dans les deux directions.':
        'Each line goes both ways from its starting point.',
    "Chaque rectangle tourne au hasard, jusqu'à ce nombre de degrés dans un sens ou dans l'autre.":
        'Each rectangle turns at random, up to this many degrees one way or the other.',
    'Chaque répétition est un peu plus petite.':
        'Each repetition is a little smaller.',
    'Chaque travail est un projet : un dossier qui contient le fichier projet, une copie des images, SVG et STL ouverts, et tous les SVG et GCODE produits.':
        'Each piece of work is a project: a folder containing the project file, a copy of the open images, SVGs and STLs, and every SVG and GCODE produced.',
    "Chaque vectorisation calculée est gardée. Cochez celles à réunir et glissez-les pour choisir l'ordre (du dessus vers le dessous) : celle du dessus reste entière, les suivantes sont découpées, comme dans l'Assemblage.":
        'Each computed vectorisation is kept. Check the ones to join and drag them to choose the order (top to bottom): the top one stays whole, the following ones are cut, as in the Assembly.',
    'Charger un SVG…':
        'Load an SVG…',
    "Chargez d'abord une image.":
        'Load an image first.',
    'Cheveux':
        'Hair',
    "Choisir des formes fermées et les unir : les contours qui se croisent à l'intérieur disparaissent.":
        'Choose closed shapes and join them: outlines crossing inside disappear.',
    'Choisir des formes fermées et leur ajouter une ombre portée (un contour décalé).':
        'Choose closed shapes and add a drop shadow (an offset outline).',
    'Choisir des surfaces et les remplir de hachures.':
        'Choose surfaces and fill them with hatching.',
    'Choisir toutes les formes pleines (sans leurs trous).':
        'Choose every solid shape (without their holes).',
    'Choisir toutes les formes pleines.':
        'Choose every solid shape.',
    'Choisir…':
        'Choose…',
    'Choisissez au moins deux calques à assembler.':
        'Choose at least two layers to assemble.',
    'Choisissez au moins deux vectorisations à mixer.':
        'Choose at least two vectorisations to mix.',
    'Choisissez au moins une vectorisation pour la mosaïque.':
        'Choose at least one vectorisation for the mosaic.',
    "Choisissez l'outil Guide, puis tracez dans les surfaces une ou plusieurs courbes directrices : par clics successifs (segments ; double-clic ou Entrée pour finir, Échap pour annuler) ou à main levée en glissant. Chaque guide est lissé en spline et recentré au milieu de la forme (en violet). « Remplir en flux » trace dans les surfaces sélectionnées des hachures qui suivent ces guides, avec l'écart et la marge ci-dessus.":
        'Choose the Guide tool, then draw one or more guide curves in the surfaces: by successive clicks (segments; double-click or Enter to finish, Esc to cancel) or freehand by dragging. Each guide is smoothed into a spline and re-centered in the middle of the shape (in purple). “Fill along the flow” draws hatching in the selected surfaces that follows these guides, with the spacing and margin above.',
    'Choisissez la vectorisation à régler et à calculer. ✓ : déjà calculée (gardée pour le Mix).':
        'Choose the vectorisation to set up and compute. ✓: already computed (kept for the Mix).',
    'Classique':
        'Classic',
    'Clic : sélectionner / désélectionner une surface. Glisser : déplacer la vue.':
        'Click: select / deselect a surface. Drag: move the view.',
    'Clic sur un trait ou hors de la feuille : aucune surface ici.':
        'Click on a line or outside the sheet: no surface here.',
    "Cochez les vectorisations calculées à utiliser : chaque rectangle de la mosaïque en reçoit une, au hasard (chacune au moins une fois s'il y a assez de rectangles).":
        'Check the computed vectorisations to use: each rectangle of the mosaic gets one, at random (each at least once if there are enough rectangles).',
    "Cochez les vectorisations à mixer ; glissez pour changer l'ordre (en haut : au-dessus).":
        'Check the vectorisations to mix; drag to change the order (top: above).',
    "Commande de pause. M0 (GRBL) : la machine s'arrête jusqu'à « Cycle Start » ou la commande ~ du logiciel d'envoi.":
        "Pause command. M0 (GRBL): the machine stops until “Cycle Start” or the sending software's ~ command.",
    'Commande qui baisse le stylo.':
        'Command that lowers the pen.',
    'Commande qui lève le stylo.':
        'Command that lifts the pen.',
    'Comme un temps de pose : +1 IL = deux fois plus de lumière.':
        'Like an exposure time: +1 EV = twice as much light.',
    'Conserver les proportions':
        'Keep proportions',
    'Contour':
        'Outline',
    'Contour des aplats':
        'Outline of flat areas',
    'Contour du dessin':
        'Drawing outline',
    'Contours':
        'Edges',
    "Contours des zones de l'image postérisée (réglages Postérisation / Flou).":
        'Outlines of the areas of the posterised image (Posterisation / Blur settings).',
    'Contraste':
        'Contrast',
    "Convertir n'importe quel fichier SVG.":
        'Convert any SVG file.',
    'Copie le projet dans un nouveau dossier, sous un autre nom (⇧⌘S).':
        'Copies the project to a new folder, under another name (⇧⌘S).',
    'Copie tous les SVG produits (vectorisation, création, fusion, SVG édité, STL…) dans le dossier de votre choix.':
        'Copies every SVG produced (vectorisation, creation, merge, edited SVG, STL…) to the folder of your choice.',
    'Coquillage':
        'Seashell',
    'Coquille':
        'Shell',
    'Couches de bruit superposées.':
        'Overlaid noise layers.',
    'Coupe les lignes trop longues (0 : sans limite).':
        'Cuts lines that are too long (0: no limit).',
    'Coupe les traits qui sortent de la page (recommandé pour le traceur).':
        'Cuts the lines that leave the page (recommended for the plotter).',
    'Courbe':
        'Curve',
    'Courbe (cardinale)':
        'Curve (cardinal)',
    'Courbe cardinale : 1 = arrondi naturel, 0 = droit, négatif = boucles.':
        'Cardinal curve: 1 = natural rounding, 0 = straight, negative = loops.',
    "Courbe entre l'écart min et max : au-dessus de 1, les lignes restent serrées plus longtemps dans les gris.":
        'Curve between min and max spacing: above 1, lines stay tight longer in the greys.',
    'courbe inconnue : {}':
        'unknown curve: {}',
    'Courbes superposées.':
        'Overlaid curves.',
    'Couronne':
        'Crown',
    "Course maximale sur l'axe X.":
        'Maximum travel on the X axis.',
    "Course maximale sur l'axe Y.":
        'Maximum travel on the Y axis.',
    'Courtes hachures':
        'Short hatching',
    'Croisillons':
        'Cross-hatching',
    'Création':
        'Creation',
    'Création : {}':
        'Creation: {}',
    'Création après booléen':
        'Creation after boolean',
    'Crée un nouveau projet dans le dossier de votre choix (⌘N).':
        'Creates a new project in the folder of your choice (⌘N).',
    'Créer le projet':
        'Create the project',
    'Côté':
        'Side',
    'Côtés':
        'Sides',
    'Dans':
        'In',
    "Dans l'image":
        'Inside the image',
    'Dans le sujet détouré':
        'Inside the cut-out subject',
    'Dans les tons plus clairs que ce seuil, les traits deviennent des hachures parallèles (direction de départ, virage limité). 0 % : jamais.':
        'In tones lighter than this threshold, strokes become parallel hatching (start direction, limited turn). 0 %: never.',
    'Delaunay : retire les arêtes plus longues (pas de grands triangles dans le clair).\nCellules : ignore les cellules plus larges (le clair reste vide).':
        'Delaunay: removes longer edges (no big triangles in light areas).\nCells: skips wider cells (light areas stay empty).',
    'Densité':
        'Density',
    'densité {} %, segments {}–{} mm':
        'density {} %, segments {}–{} mm',
    'Dentelle':
        'Lace',
    'Depuis un SVG…':
        'From an SVG…',
    'Des dents de scie (0 %) à la sinusoïde (100 %). Visible surtout avec des vagues larges.':
        'From saw teeth (0 %) to a sine wave (100 %). Mostly visible with wide waves.',
    "Des lignes qui suivent les contours et les dégradés de l'image, serrées dans le sombre, écartées dans le clair, sans jamais se toucher.":
        "Lines that follow the image's edges and gradients, tight in the dark, wide apart in the light, never touching.",
    'Des points répartis selon les tons (nombreux dans le sombre), dessinés en formes, reliés en un seul trait (TSP), ou en diagramme de Voronoï ou de Delaunay.':
        'Points spread according to the tones (many in the dark), drawn as shapes, joined into a single line (TSP), or as a Voronoi or Delaunay diagram.',
    "Des traits continus partent des zones les plus sombres et « effacent » ce qu'ils couvrent, jusqu'à reproduire la densité voulue.":
        'Continuous strokes start from the darkest areas and “erase” what they cover, until the wanted density is reached.',
    'Dessin précédent':
        'Previous drawing',
    'Dessin suivant':
        'Next drawing',
    'Dessin SVG (*.svg)':
        'SVG drawing (*.svg)',
    'Dessiner la création (sans image).':
        'Draw the creation (without an image).',
    'Dessinez le contour de la zone à main levée.':
        'Draw the outline of the zone freehand.',
    'Dessins replacés dans la surface de travail.':
        'Drawings placed back in the work area.',
    'Dessus':
        'Top',
    "Dessus : les faces tournées vers le haut de l'objet (le dessus d'une extrusion). Côtés : toutes les autres. Toutes : chaque face visible.":
        'Top: faces turned towards the top of the object (the top of an extrusion). Sides: all the others. All: every visible face.',
    'Diamètre des gouttes (± 20 % au hasard).':
        'Diameter of the drops (± 20 % at random).',
    'Dimensions choisies':
        'Chosen dimensions',
    'Dimensions et rotation':
        'Dimensions and rotation',
    'Dimensions indiquées dans le fichier SVG.':
        'Dimensions given in the SVG file.',
    'Direction':
        'Direction',
    "Direction de l'ombre : 0° vers la droite, 90° vers le bas, 180° vers la gauche, 270° vers le haut. Elle reste la même si on tourne le dessin.":
        'Shadow direction: 0° to the right, 90° down, 180° to the left, 270° up. It stays the same if the drawing is rotated.',
    'Direction des lignes dans les aplats (0° : horizontales).':
        'Direction of the lines in flat areas (0°: horizontal).',
    'Direction et hachures':
        'Direction and hatching',
    'Direction générale.':
        'Overall direction.',
    "Directions essayées à chaque pas. Peu = traits anguleux, motifs (3, 4, 6 : triangles, carrés, hexagones) ; beaucoup = suit l'image de près.":
        'Directions tried at each step. Few = angular strokes, patterns (3, 4, 6: triangles, squares, hexagons); many = follows the image closely.',
    'Directions permises pour le premier segment de chaque trait (de min à max ; −180° → 180° : toutes).':
        'Directions allowed for the first segment of each stroke (from min to max; −180° → 180°: all).',
    'Distance':
        'Distance',
    'Distance du stylo au centre de la roue : petit = doux, grand = boucles.':
        "Distance from the pen to the wheel's center: small = gentle, large = loops.",
    "Distance entre deux hachures. Proche de l'épaisseur du trait : aplat.":
        'Distance between two hatch lines. Close to the line thickness: solid fill.',
    "Distance entre deux hachures. Proche de l'épaisseur du trait : forme pleine.":
        'Distance between two hatch lines. Close to the line thickness: solid shape.',
    'Distance entre deux spires ou deux lignes.':
        'Distance between two turns or two lines.',
    'Distance maximale que le traceur peut parcourir depuis son origine (0 : sans limite). Les dessins sont placés dans cette zone ; en dehors, la feuille est grisée et le GCODE signale les traits inaccessibles.':
        'Maximum distance the plotter can travel from its origin (0: no limit). Drawings are placed inside this area; outside it the sheet is greyed and the GCODE reports unreachable lines.',
    'Distance minimale entre deux lignes (0 = elles peuvent se croiser).':
        'Minimum distance between two lines (0 = they may cross).',
    'Donnez un nom au projet.':
        'Give the project a name.',
    'Dossier de sortie':
        'Output folder',
    'Dossier du projet : {}':
        'Project folder: {}',
    'Dossier où créer le projet':
        'Folder in which to create the project',
    'Double-clic pour taper une valeur.':
        'Double-click to type a value.',
    'Droite':
        'Right',
    'Du dessus vers le dessous : le premier calque reste entier, chacun des suivants est découpé par tous ceux qui sont au-dessus de lui. Le SVG édité a la priorité : il est toujours au-dessus.':
        'From top to bottom: the first layer stays whole, each following one is cut by all those above it. The edited SVG has priority: it is always on top.',
    'Durée':
        'Duration',
    "Décalage de l'ombre sur la feuille. Les formes choisies qui ont déjà une ombre sont mises à jour en direct.":
        'Offset of the shadow on the sheet. Chosen shapes that already have a shadow are updated live.',
    "Décalage de l'ombre.":
        'Shadow offset.',
    'Décalage entre X et Y.':
        'Offset between X and Y.',
    'Décalage X':
        'X offset',
    'Décalage Y':
        'Y offset',
    'Décoché : la même déformation pour toutes (formes emboîtées).':
        'Unchecked: the same distortion for all (nested shapes).',
    'Décoché : seules les parois sont extrudées (comme des rubans), sans dessus ni dessous.':
        'Unchecked: only the walls are extruded (like ribbons), with no top or bottom.',
    'Défaut':
        'Default',
    'Déformation différente pour chaque forme':
        'Different distortion for each shape',
    'Déforme les formes : effet organique.':
        'Distorts the shapes: organic effect.',
    'Départ max':
        'Max start',
    'Départ min':
        'Min start',
    'Départs':
        'Starts',
    'Déphasage':
        'Phase shift',
    'Déphasage ajouté à chaque répétition : effet de tissage.':
        'Phase shift added at each repetition: weaving effect.',
    'Déplacer':
        'Move',
    'Déplacer les gouttes':
        'Move the drops',
    'Détails':
        'Details',
    'Détourage':
        'Cut-out',
    "Détourage ({}) : sujet = {} % de l'image. Ajustez Seuil / Marge sujet si besoin.":
        'Cut-out ({}): subject = {} % of the image. Adjust Threshold / Subject margin if needed.',
    'Détourer':
        'Cut out',
    "Efface l'assemblage : la fusion et les calques découpés sont oubliés, les calques, l'ordre, l'opération, le masque et les stylos reviennent par défaut. Les fichiers déjà enregistrés restent dans le dossier du projet.":
        'Clears the assembly: the merge and cut layers are forgotten, the layers, order, operation, mask and pens return to default. Files already saved stay in the project folder.',
    'Effacement':
        'Erasing',
    'Effacer':
        'Clear',
    'Effacer les zones':
        'Clear the zones',
    "Effacer tout le contenu de l'Édition SVG (SVG ouverts, hachures, ombres, guides, bordure, historique) ?\nLes fichiers déjà enregistrés dans le projet sont conservés.":
        'Erase all the content of SVG Editing (open SVGs, hatching, shadows, guides, border, history)?\nFiles already saved in the project are kept.',
    'Ellipse':
        'Ellipse',
    'En grille':
        'On a grid',
    'En travers : chaque hachure coupe les guides à angle droit. Le long : les hachures suivent les guides.':
        'Across: each hatch line cuts the guides at a right angle. Along: the hatch lines follow the guides.',
    'En travers des guides':
        'Across the guides',
    'Enchaîner les traits qui se touchent':
        'Chain lines that touch',
    'Engrenages':
        'Gears',
    "Enlève l'objet actif du document.":
        'Removes the active object from the document.',
    "Enlève l'ombre des formes choisies.":
        'Removes the shadow from the chosen shapes.',
    'Enlève la bordure.':
        'Removes the border.',
    'Enlève les gouttes des formes choisies.':
        'Removes the drops from the chosen shapes.',
    "Enlève les hachures de l'ombre des formes choisies.":
        'Removes the hatching from the shadow of the chosen shapes.',
    'Enlève les hachures des formes choisies.':
        'Removes the hatching from the chosen shapes.',
    'Enlève les hachures des surfaces sélectionnées.':
        'Removes the hatching from the selected surfaces.',
    "Enregistre <projet>_stl.svg avec les seuls contours visibles, tel que l'objet est orienté et placé ; il peut ensuite être converti en GCODE ou repris dans l'Édition SVG.":
        'Saves <project>_stl.svg with only the visible outlines, as the object is oriented and placed; it can then be turned into GCODE or reused in SVG Editing.',
    "Enregistre ce qui est affiché sous le nom de votre choix (⌥⌘S) : le SVG, ou l'image.":
        'Saves what is displayed under the name of your choice (⌥⌘S): the SVG, or the image.',
    "Enregistre l'ensemble (tous les SVG, hachures, ombres, bordure) dans un nouveau fichier SVG.":
        'Saves everything (all SVGs, hatching, shadows, border) in a new SVG file.',
    "Enregistre l'image telle qu'elle est maintenant (cadrage, lumière, détourage ; filtrée si le filtre est affiché) en PNG ou JPEG.":
        'Saves the image as it is now (framing, light, cut-out; filtered if the filter is shown) as PNG or JPEG.',
    "Enregistre l'objet extrudé en fichier STL (en mm), pour l'imprimer en 3D ou l'ouvrir dans un autre logiciel.":
        'Saves the extruded object as an STL file (in mm), to 3D print it or open it in other software.',
    'Enregistre le projet (⌘S) : image, réglages, tracés, SVG édité, STL. Les SVG et GCODE sont déjà dans son dossier.':
        'Saves the project (⌘S): image, settings, drawings, edited SVG, STL. SVG and GCODE files are already in its folder.',
    'Enregistrement impossible : {}':
        'Saving failed: {}',
    'Enregistrer':
        'Save',
    'Enregistrer ici':
        'Save here',
    "Enregistrer l'image sous":
        'Save the image as',
    'Enregistrer le projet':
        'Save the project',
    'Enregistrer le projet sous…':
        'Save the project as…',
    'Enregistrer le SVG':
        'Save the SVG',
    'Enregistrer le tracé sous':
        'Save the drawing as',
    'Enregistrer sous…':
        'Save as…',
    'Enregistré : {}':
        'Saved: {}',
    'Entourez une zone (un visage…), puis réglez le style deux fois : « Zone de détail » (fin) et « Hors des zones » (plus grossier) — comme une photo nette sur fond flou.':
        'Outline a zone (a face…), then set the style twice: “Detail zone” (fine) and “Outside zones” (coarser) — like a sharp photo on a blurred background.',
    "Envoi vers l'Édition SVG":
        'Sending to SVG Editing',
    "Envoyer vers l'Édition SVG":
        'Send to SVG Editing',
    'Erreur : {}':
        'Error: {}',
    'Escalier':
        'Staircase',
    'Espace blanc entre deux rectangles.':
        'White space between two rectangles.',
    'Espace entre deux cellules voisines.':
        'Space between two neighbouring cells.',
    'Espace laissé entre les hachures et les traits de la surface.':
        "Space left between the hatching and the surface's lines.",
    'Espacement':
        'Spacing',
    'Espacement des points du contour (0 = tous les pixels).':
        'Spacing of the outline points (0 = every pixel).',
    'Export des GCODE':
        'Exporting the GCODEs',
    'Export du STL en SVG':
        'Exporting the STL as SVG',
    'Export impossible : {}':
        'Export failed: {}',
    'Export STL':
        'STL export',
    "Exporte les contours visibles en SVG et les ouvre dans l'onglet Édition SVG (ombres, hachures, union…).":
        'Exports the visible outlines as SVG and opens them in the SVG Editing tab (shadows, hatching, union…).',
    'Exporter':
        'Export',
    'Exporter en STL…':
        'Export as STL…',
    'Exporter en SVG':
        'Export as SVG',
    "Exporter l'aperçu sous…":
        'Export the preview as…',
    "Exporter l'extrusion en STL":
        'Export the extrusion as STL',
    "Exporter l'image":
        'Export the image',
    "Exporter l'image…":
        'Export the image…',
    'Exporter les GCODE dans':
        'Export the GCODEs to',
    'Exporter les GCODE…':
        'Export the GCODEs…',
    'Exporter les SVG dans':
        'Export the SVGs to',
    'Exporter les SVG…':
        'Export the SVGs…',
    'Exposition':
        'Exposure',
    'Extrusion : {} mm':
        'Extrusion: {} mm',
    'Extrusion du SVG':
        'SVG extrusion',
    'Extrusion enregistrée en STL : {}':
        'Extrusion saved as STL: {}',
    'Extérieur : les gouttes pendent sous les bords du bas. Intérieur : elles coulent dans la forme depuis les bords du haut.':
        'Outside: drops hang under the bottom edges. Inside: they run into the shape from the top edges.',
    'Face':
        'Front',
    'Faces':
        'Faces',
    'Faces inconnues.':
        'Unknown faces.',
    "Faire couler des gouttes d'eau des contours des formes choisies.":
        'Make water drops run from the outlines of the chosen shapes.',
    "Faites d'abord un détourage du sujet (onglet Image).":
        'Cut out the subject first (Image tab).',
    "Faites d'abord une mosaïque.":
        'Make a mosaic first.',
    'Famille de dessins génératifs.':
        'Family of generative drawings.',
    'Façon de relier les sommets.':
        'How the vertices are joined.',
    'Ferme les petits espaces entre deux traits qui ne se touchent pas tout à fait, pour que la surface soit bien fermée.':
        "Closes small gaps between two lines that don't quite touch, so the surface is properly closed.",
    'Feuille':
        'Sheet',
    'Feuille en {}':
        'Sheet in {}',
    'Feuille en {} (⌘L pour basculer). Toutes les sorties suivent : vectorisation, création, assemblage, SVG édité, GCODE.':
        'Sheet in {} (⌘L to switch). Every output follows: vectorisation, creation, assembly, edited SVG, GCODE.',
    'Feuille en {} : {} fichier(s) réécrit(s).':
        'Sheet in {}: {} file(s) rewritten.',
    'Fichier':
        'File',
    "Fichier GCODE affiché : il est relu tel que la machine l'exécutera.":
        'GCODE file shown: it is read back exactly as the machine will run it.',
    'Fichier GCODE à prévisualiser':
        'GCODE file to preview',
    'Fichier STL (*.stl)':
        'STL file (*.stl)',
    'Fichiers réécrits au format {}.':
        'Files rewritten in {} format.',
    'Fichiers SVG':
        'SVG files',
    'Fichiers à convertir':
        'Files to convert',
    'Figures de Lissajous':
        'Lissajous figures',
    'Filtrage':
        'Filtering',
    'Filtre':
        'Filter',
    'Fleur':
        'Flower',
    'Floraison':
        'Blooming',
    'Flou':
        'Blur',
    "Flou ajouté avant de tracer (en plus de celui de l'onglet Image) : moins de petits détails.":
        "Blur added before tracing (on top of the Image tab's): fewer small details.",
    "Flou de l'image : les vagues suivent des tons plus doux.":
        'Image blur: the waves follow softer tones.',
    'fonction non autorisée dans « {} »':
        'function not allowed in “{}”',
    'Fond blanc':
        'White background',
    'Fondu':
        'Blend',
    'Fondu entre le sujet et le blanc.':
        'Blend between the subject and the white.',
    'Format':
        'Format',
    'Format changé':
        'Format changed',
    'Format du papier':
        'Paper size',
    'Format inconnu : {} (choix : {})':
        'Unknown format: {} (choices: {})',
    'Forme':
        'Shape',
    'Forme : {} ({} tracé(s))':
        'Shape: {} ({} path(s))',
    'Forme de base':
        'Base shape',
    'Forme de bordure inconnue : {}':
        'Unknown border shape: {}',
    'Forme inconnue : {} (choix : {})':
        'Unknown shape: {} (choices: {})',
    'Forme personnalisée':
        'Custom shape',
    'Forme personnalisée : {} ({} points).':
        'Custom shape: {} ({} points).',
    'Formes':
        'Shapes',
    'Formes fermées pleines':
        'Solid closed shapes',
    'Formes sans contact':
        "Shapes don't touch",
    'formule vide':
        'empty formula',
    'Formule « {} » : {}':
        'Formula “{}”: {}',
    'Formules (pour chaque forme n° i)':
        'Formulas (for each shape no. i)',
    'Freinage des pendules : plus fort = spirale plus courte.':
        'Pendulum damping: stronger = shorter spiral.',
    'Fréquence X':
        'X frequency',
    'Fréquence Y':
        'Y frequency',
    'Fréquences':
        'Frequencies',
    'Fusionne les formes choisies (au moins deux, ou une forme dont le contour se croise lui-même).':
        'Merges the chosen shapes (at least two, or a shape whose outline crosses itself).',
    'Fusionner les calques':
        'Merge the layers',
    'Gamma':
        'Gamma',
    'Garder seulement le plus grand objet':
        'Keep only the largest object',
    'GCODE':
        'GCODE',
    'GCODE (*.gcode *.nc *.ngc *.gc *.tap);;Tous (*)':
        'GCODE (*.gcode *.nc *.ngc *.gc *.tap);;All (*)',
    'GCODE {} : {} lignes, {} mouvements, {} levers de stylo · tracé {} m · à vide {} m · {} min {} s{}':
        'GCODE {}: {} lines, {} moves, {} pen lifts · drawn {} m · travel {} m · {} min {} s{}',
    'GCODE — {} × {} mm':
        'GCODE — {} × {} mm',
    "Glisser : horizontalement, rotation autour de l'axe Y ; verticalement, autour de l'axe X (3D).":
        'Drag: horizontally, rotation around the Y axis; vertically, around the X axis (3D).',
    "Glisser autour de l'image pour la faire tourner (⇧ : pas de 15°).":
        'Drag around the image to rotate it (⇧: 15° steps).',
    'Glisser autour du centre : rotation dans le plan (axe Z ; ⇧ : pas de 15°).':
        'Drag around the center: rotation in the plane (Z axis; ⇧: 15° steps).',
    'Glisser autour du dessin pour le faire tourner (⇧ : par pas de 15°).':
        'Drag around the drawing to rotate it (⇧: in 15° steps).',
    "Glisser en s'éloignant / se rapprochant du centre pour agrandir / réduire (proportions selon le verrou).":
        'Drag away from / towards the center to enlarge / shrink (proportions according to the lock).',
    "Glisser en s'éloignant / se rapprochant du centre pour agrandir / réduire l'image sur la feuille.":
        'Drag away from / towards the center to enlarge / shrink the image on the sheet.',
    "Glisser en s'éloignant / se rapprochant du centre pour agrandir / réduire.":
        'Drag away from / towards the center to enlarge / shrink.',
    "Glisser en s'éloignant / se rapprochant du centre.":
        'Drag away from / towards the center.',
    "Glisser l'image pour la déplacer sur la feuille.":
        'Drag the image to move it on the sheet.',
    "Glisser pour déplacer la création (⇧ : à l'horizontale ou à la verticale).":
        'Drag to move the creation (⇧: horizontally or vertically).',
    'Glisser pour déplacer le dessin sur la feuille.':
        'Drag to move the drawing on the sheet.',
    'Glisser pour élargir ou réduire le panneau des outils (double-clic : largeur par défaut).':
        'Drag to widen or narrow the tools panel (double-click: default width).',
    'Glisser un SVG pour le déplacer sur la feuille (⇧ : horizontalement ou verticalement).':
        'Drag an SVG to move it on the sheet (⇧: horizontally or vertically).',
    "Glissez autour de l'image pour la tourner (⇧ : pas de 15°).":
        'Drag around the image to rotate it (⇧: 15° steps).',
    "Glissez l'image pour la déplacer.":
        'Drag the image to move it.',
    "Glissez pour agrandir ou réduire l'image.":
        'Drag to enlarge or shrink the image.',
    "Glissez sur l'image pour tracer la zone":
        'Drag on the image to draw the zone',
    "Glissez sur l'image pour tracer une ellipse.":
        'Drag on the image to draw an ellipse.',
    "Glissez un SVG dans l'aperçu pour ":
        'Drag an SVG in the preview to ',
    'Glissez une goutte le long de son contour.':
        'Drag a drop along its outline.',
    'Glissez une image ici\nou cliquez sur Open':
        'Drop an image here\nor click Open',
    'Goutte déplacée':
        'Drop moved',
    'Goutte inconnue.':
        'Unknown drop.',
    'Gouttes':
        'Drops',
    "Gouttes d'eau":
        'Water drops',
    'Gouttes retirées':
        'Drops removed',
    'GrabCut (fond uniforme)':
        'GrabCut (plain background)',
    'GrabCut : marge autour du sujet. Tout ce qui est dans cette marge est considéré comme du fond.':
        'GrabCut: margin around the subject. Everything inside this margin is treated as background.',
    'Graine':
        'Seed',
    'Gris + flou + postérisation. La spirale et les lignes utiliseront cette image.':
        'Grey + blur + posterisation. The spiral and the lines will use this image.',
    'Guide':
        'Guide',
    'Guide ajouté':
        'Guide added',
    'Guide en segments : {} point{}. Cliquez les points suivants ; double-clic ou Entrée pour terminer, Échap pour annuler, ⌫ pour retirer le dernier point.':
        'Segment guide: {} point{}. Click the next points; double-click or Enter to finish, Esc to cancel, ⌫ to remove the last point.',
    'Guide trop court : il doit mesurer au moins quelques millimètres.':
        'Guide too short: it must be at least a few millimetres long.',
    "Génère le GCODE de tous les tracés (réglages de l'onglet GCODE) dans le dossier de votre choix.":
        'Generates the GCODE of every drawing (GCODE tab settings) in the folder of your choice.',
    'Générateur':
        'Generator',
    'Génération du GCODE':
        'Generating the GCODE',
    'Générer':
        'Generate',
    'Générer le GCODE':
        'Generate the GCODE',
    "Hachure (ou rehachure avec les réglages actuels) l'ombre des formes choisies.":
        'Hatches (or re-hatches with the current settings) the shadow of the chosen shapes.',
    "Hachurer l'ombre":
        'Hatch the shadow',
    'Hachurer la sélection':
        'Hatch the selection',
    'Hachurer les formes':
        'Hatch the shapes',
    'Hachures':
        'Hatching',
    "Hachures d'abord, puis pause pour changer de stylo":
        'Hatching first, then pause to change pens',
    "Hachures de l'ombre":
        'Shadow hatching',
    'Hachures des formes':
        'Shape hatching',
    'Hachures en flux':
        'Flow hatching',
    'Hachures en flux (guides)':
        'Flow hatching (guides)',
    'Hachures formes':
        'Shape hatching',
    'Hachures ombres':
        'Shadow hatching',
    'Hachures qui suivent les guides dans les surfaces sélectionnées (remplace leur ancien remplissage). « Retirer » les enlève.':
        'Hatching that follows the guides in the selected surfaces (replaces their previous fill). “Remove” takes it away.',
    'Hachurés':
        'Hatched',
    'Harmonographe':
        'Harmonograph',
    'Hauteur':
        'Height',
    'Hauteur des vagues dans les zones sombres.':
        'Height of the waves in dark areas.',
    'Hauteur du dessin (avant rotation).':
        'Height of the drawing (before rotation).',
    'Hexagones en spirale':
        'Spiralling hexagons',
    "Hors de l'image":
        'Outside the image',
    'Hors des zones':
        'Outside zones',
    'IA (sujet principal)':
        'AI (main subject)',
    'IA : reconnaît le sujet (personne, animal, objet) sur la plupart des photos.\nGrabCut : sans téléchargement ; marche bien si le fond est assez uniforme et le sujet dans le cadre.':
        'AI: recognises the subject (person, animal, object) on most photos.\nGrabCut: no download; works well if the background is fairly plain and the subject inside the frame.',
    "Il faut d'abord ":
        'You first need ',
    'Image':
        'Image',
    "Image d'origine : filtre, lumière et fond blanc remis à zéro (le détourage reste disponible via « Fond blanc »).":
        'Original image: filter, light and white background reset (the cut-out stays available via “White background”).',
    'Image enregistrée : {}':
        'Image saved: {}',
    'Image entière, sans rotation, ajustée et centrée sur la feuille.':
        'Whole image, no rotation, fitted and centered on the sheet.',
    'Image PNG (*.png);;Image JPEG (*.jpg *.jpeg)':
        'PNG image (*.png);;JPEG image (*.jpg *.jpeg)',
    'Image PNG (*.png);;JPEG (*.jpg)':
        'PNG image (*.png);;JPEG (*.jpg)',
    'Image recadrée / tournée : refaites le filtre, le détourage et la vectorisation.':
        'Image cropped / rotated: redo the filter, the cut-out and the vectorisation.',
    'Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)':
        'Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)',
    'Importer un SVG à extruder…':
        'Import an SVG to extrude…',
    "Importez d'abord un SVG à extruder (onglet 3D).":
        'Import an SVG to extrude first (3D tab).',
    "Importez d'abord un SVG à extruder.":
        'Import an SVG to extrude first.',
    "Impossible d'enregistrer l'image : {}":
        'Cannot save the image: {}',
    "Impossible d'enregistrer le projet : {}":
        'Cannot save the project: {}',
    "Impossible d'ouvrir le projet : {}":
        'Cannot open the project: {}',
    "Impossible d'ouvrir {} : {}":
        'Cannot open {}: {}',
    "Impossible d'utiliser ce SVG : {}":
        'Cannot use this SVG: {}',
    'Impossible de créer le projet : {}':
        'Cannot create the project: {}',
    'Impossible de lire les réglages : {}':
        'Cannot read the settings: {}',
    'Impossible de lire {} : {}':
        'Cannot read {}: {}',
    'Incliner':
        'Tilt',
    "Influence des contours et dégradés de l'image. 0 % : toutes les lignes suivent la direction de repli.":
        "Influence of the image's edges and gradients. 0 %: every line follows the fallback direction.",
    'Interstices':
        'Gaps',
    'Iso':
        'Iso',
    'Itérations':
        'Iterations',
    "l'objet 3D (lignes et remplissage)":
        'the 3D object (lines and fill)',
    "l'ombre de l'objet 3D":
        "the 3D object's shadow",
    "L'Édition SVG contient déjà un document. Le remplacer par l'objet 3D ?\n(Pour l'ajouter au document existant, utilisez « Ajouter des SVG… » avec le fichier <projet>_stl.svg.)":
        'SVG Editing already contains a document. Replace it with the 3D object?\n(To add it to the existing document, use “Add SVGs…” with the file <project>_stl.svg.)',
    "L'épaisseur de l'extrusion doit être positive.":
        'The extrusion thickness must be positive.',
    "La courbe s'enroule vers le centre (augmentez Périodes).":
        'The curve winds towards the center (increase Periods).',
    'la création':
        'the creation',
    'La création':
        'The creation',
    'La création en cours (onglet Création).':
        'The current creation (Creation tab).',
    'La création est entièrement hors de la feuille.':
        'The creation is entirely outside the sheet.',
    "La création générée est sélectionnée (cadre orange) : choisissez un outil puis glissez dans l'aperçu, ou tapez les valeurs. « Incliner » la fait basculer en 3D (axes X et Y).":
        'The generated creation is selected (orange frame): choose a tool and drag in the preview, or type the values. “Tilt” tips it in 3D (X and Y axes).',
    'La dernière vectorisation calculée (onglet Vectorisation).':
        'The last computed vectorisation (Vectorisation tab).',
    'La feuille ({} mm) est plus large que la machine ({} mm).':
        'The sheet ({} mm) is wider than the machine ({} mm).',
    'La hauteur des vagues varie en douceur le long du trait.':
        'The wave height changes smoothly along the line.',
    'La largeur doit être positive.':
        'The width must be positive.',
    "La rotation et le recadrage changent l'image : le filtre, le détourage et les vectorisations sont à refaire. La taille et la position ne font que replacer les tracés.":
        'Rotating and cropping change the image: the filter, cut-out and vectorisations must be redone. Size and position only move the drawings.',
    "La silhouette de l'objet, décalée sur la feuille, dessinée derrière lui (comme l'ombre de l'Édition SVG). Elle n'est pas dans le fichier STL exporté.":
        "The object's silhouette, offset on the sheet, drawn behind it (like the shadow in SVG Editing). It is not in the exported STL file.",
    'La vectorisation':
        'The vectorisation',
    'La zone de détail devient le sujet détouré (onglet Image, Détourage).':
        'The detail zone becomes the cut-out subject (Image tab, Cut-out).',
    'Langue':
        'Language',
    'Largeur':
        'Width',
    'Largeur (X)':
        'Width (X)',
    "Largeur de la transition entre la zone nette et le reste, jusqu'à 200 mm (sauf Contour : coupure nette).":
        'Width of the transition between the sharp zone and the rest, up to 200 mm (except Outline: sharp cut).',
    'Largeur du dessin (avant rotation).':
        'Width of the drawing (before rotation).',
    'Largeur du dessin sur la feuille.':
        'Width of the drawing on the sheet.',
    'Largeur du panneau par défaut':
        'Default panel width',
    'Largeur effacée':
        'Erased width',
    'Largeur vagues':
        'Wave width',
    "Largeur éclaircie sous un trait, en % de l'épaisseur du stylo.":
        'Width lightened under a stroke, as a % of the pen thickness.',
    'Lasso':
        'Lasso',
    "LBG (Linde-Buzo-Gray) : chaque point porte la même quantité d'encre ; les cellules trop chargées sont coupées en deux, les trop légères supprimées. Répartition plus régulière, dégradés plus doux, sans grappes.\nLloyd : chaque point va au centre de sa cellule.":
        'LBG (Linde-Buzo-Gray): each point carries the same amount of ink; overloaded cells are split in two, too light ones removed. More even spread, softer gradients, no clusters.\nLloyd: each point moves to the center of its cell.',
    'LBG (plus régulier)':
        'LBG (more even)',
    'Le dessin choisi remplace le polygone : il est agrandi, tourné et déplacé par les formules.':
        'The chosen drawing replaces the polygon: it is scaled, rotated and moved by the formulas.',
    'Le document doit garder au moins un SVG.':
        'The document must keep at least one SVG.',
    'le déplacer (⇧ : horizontalement ou verticalement).':
        'move it (⇧: horizontally or vertically).',
    'Le détourage est vide.':
        'The cut-out is empty.',
    'Le détourage par IA utilise un modèle de 43 Mo, à télécharger une seule fois dans :\n{}\n\nLe télécharger maintenant ?':
        'AI cut-out uses a 43 MB model, downloaded once into:\n{}\n\nDownload it now?',
    'le faire tourner (⇧ : pas de 15°).':
        'rotate it (⇧: 15° steps).',
    'Le fichier STL ne contient aucune facette.':
        'The STL file contains no facet.',
    "Le guide est placé au milieu, entre les deux bords de la surface qu'il traverse (ligne médiane).":
        'The guide is placed in the middle, between the two edges of the surface it crosses (median line).',
    'Le long des guides':
        'Along the guides',
    "Le moteur IA (onnxruntime) n'est pas installé : utilisez GrabCut, ou installez-le avec « pip install onnxruntime ».":
        'The AI engine (onnxruntime) is not installed: use GrabCut, or install it with “pip install onnxruntime”.',
    'Le projet « {} » existe déjà dans ce dossier. Choisissez un autre nom, ou ouvrez-le.':
        'The project “{}” already exists in this folder. Choose another name, or open it.',
    'Le projet « {} » existe déjà dans {}.':
        'The project “{}” already exists in {}.',
    "Le stylo s'éloigne (+) ou se rapproche (−) à chaque répétition.":
        'The pen moves away (+) or closer (−) at each repetition.',
    "Le SVG de l'onglet Édition SVG (un ou plusieurs fichiers, avec leurs hachures, ombres et bordure).":
        'The SVG from the SVG Editing tab (one or more files, with their hatching, shadows and border).',
    'Le SVG hachuré est tracé en deux passes : toutes les hachures (1er stylo), une pause, puis tous les contours (2e stylo).':
        'The hatched SVG is plotted in two passes: all the hatching (1st pen), a pause, then all the outlines (2nd pen).',
    'Le SVG ne contient aucune forme à extruder.':
        'The SVG contains no shape to extrude.',
    'Lecture du STL':
        'Reading the STL',
    'Les arêtes entre deux facettes qui font un angle plus grand que ceci sont dessinées (en plus du contour apparent). 0 : toutes les arêtes des facettes visibles (fil de fer sans lignes cachées).':
        'Edges between two facets meeting at an angle larger than this are drawn (in addition to the silhouette). 0: every edge of the visible facets (wireframe without hidden lines).',
    "Les calques n'ont pas tous le format choisi : régénérez-les ou changez de format.":
        "The layers don't all have the chosen format: regenerate them or change the format.",
    'les contours des ombres':
        'the shadow outlines',
    'les contours des SVG (et la bordure)':
        'the SVG outlines (and the border)',
    "Les curseurs du style règlent l'extérieur des zones. Les réglages grisés sont communs.":
        "The style's sliders set the outside of the zones. Greyed settings are shared.",
    "Les curseurs du style règlent l'intérieur des zones (et toute l'image s'il n'y a pas de zone).":
        "The style's sliders set the inside of the zones (and the whole image if there is no zone).",
    "Les dernières modifications du projet ne sont pas enregistrées.\nVoulez-vous l'enregistrer avant de continuer ?":
        'The latest changes to the project are not saved.\nDo you want to save it before continuing?',
    'Les dimensions doivent être positives.':
        'Dimensions must be positive.',
    'Les fichiers seront enregistrés dans {}':
        'Files will be saved in {}',
    "Les formes choisies n'ont pas d'ombre.":
        'The chosen shapes have no shadow.',
    'les hachures des formes et surfaces':
        'the hatching of shapes and surfaces',
    'les hachures des ombres':
        'the shadow hatching',
    'Les hachures sont tracées en zigzag quand le raccord reste dans la surface.':
        'Hatch lines are drawn in a zigzag when the connection stays inside the surface.',
    'Les lignes plus courtes sont supprimées.':
        'Shorter lines are removed.',
    'Les rectangles tournés à la main reprennent leur angle au hasard.':
        'Rectangles turned by hand go back to their random angle.',
    'les vectorisations (et leur mix)':
        'the vectorisations (and their mix)',
    'Lignes':
        'Lines',
    'Lignes de flux':
        'Flow lines',
    'Lignes de flux : écart {}–{} mm, contours {} %, repli {}°':
        'Flow lines: spacing {}–{} mm, edges {} %, fallback {}°',
    'Lignes droites':
        'Straight lines',
    'Lignes plus courtes ignorées.':
        'Shorter lines are ignored.',
    'Lignes radiales':
        'Radial lines',
    'Lignes visibles':
        'Visible lines',
    "Limite la création à une zone de la photo.\n« Autour du sujet détouré » : par exemple un champ de flux en fond, qui s'arrête au bord du sujet.\nLes masques « sujet » ont besoin d'un détourage (onglet Image).":
        "Limits the creation to an area of the photo.\n“Around the cut-out subject”: for example a flow field in the background that stops at the subject's edge.\n“Subject” masks need a cut-out (Image tab).",
    'Limite le nombre de segments tracés (0 : sans limite). Pratique pour un tracé plus rapide, plus léger.':
        'Limits the number of segments drawn (0: no limit). Handy for a faster, lighter plot.',
    'Lissage':
        'Smoothing',
    'Lissage coins':
        'Corner smoothing',
    'Lissage de la direction : faible = suit chaque détail ; fort = grands mouvements souples.':
        'Smoothing of the direction: low = follows every detail; high = broad, supple movements.',
    'Lloyd':
        'Lloyd',
    'Lloyd (classique)':
        'Lloyd (classic)',
    'Longueur':
        'Length',
    'Longueur (Y)':
        'Length (Y)',
    "Longueur d'un pas.":
        'Length of a step.',
    'Longueur la plus courte (du contour au bas de la goutte).':
        'Shortest length (from the outline to the bottom of the drop).',
    "Longueur la plus courte d'un segment. Courts : plus de détails.":
        'Shortest length of a segment. Short: more detail.',
    'Longueur la plus longue : chaque goutte est tirée au hasard entre les deux.':
        'Longest length: each drop is drawn at random between the two.',
    "Longueur la plus longue d'un segment. Longs : coups de crayon plus tendus.":
        'Longest length of a segment. Long: tauter pencil strokes.',
    'Longueur max':
        'Max length',
    "Longueur maximale d'un trait continu (sans lever le stylo).":
        'Maximum length of a continuous stroke (without lifting the pen).',
    "Longueur maximale d'une ligne (pas).":
        'Maximum length of a line (steps).',
    'Longueur min':
        'Min length',
    'Luminosité':
        'Brightness',
    'Lumière':
        'Light',
    'Machine (GRBL Servo)':
        'Machine (GRBL Servo)',
    'Marbre':
        'Marble',
    'Marge':
        'Margin',
    'Marge au bord':
        'Edge margin',
    'Marge sujet':
        'Subject margin',
    'Masque':
        'Mask',
    'Masque de la création':
        'Creation mask',
    'Masque inconnu : {}':
        'Unknown mask: {}',
    'Mettre à jour':
        'Update',
    'Mix':
        'Mix',
    'Mix des vectorisations':
        'Mix of the vectorisations',
    'Mix des vectorisations (du dessus vers le dessous) : {} ; opération : {}':
        'Mix of the vectorisations (top to bottom): {}; operation: {}',
    'Mixer':
        'Mix',
    'Mixer les vectorisations':
        'Mix the vectorisations',
    'Mode':
        'Mode',
    "Mode d'édition":
        'Editing mode',
    'Modèle':
        'Preset',
    'Modèle de détourage':
        'Cut-out model',
    "Modèle de détourage introuvable : téléchargez-le d'abord.":
        'Cut-out model not found: download it first.',
    "Modèle « {} ». Modifiez les réglages : l'aperçu suit en direct.":
        'Preset “{}”. Change the settings: the preview follows live.',
    'Mon projet':
        'My project',
    'Mosaïque':
        'Mosaic',
    'Mosaïque de {} case{} ({}{}{}) : {}':
        'Mosaic of {} cell{} ({}{}{}): {}',
    'Mosaïque des vectorisations':
        'Mosaic of the vectorisations',
    'Méthode':
        'Method',
    'Méthode de détourage':
        'Cut-out method',
    'Méthode inconnue : {} (choix : {})':
        'Unknown method: {} (choices: {})',
    'Même graine = même champ.':
        'Same seed = same field.',
    'Même graine = même hasard = même dessin.':
        'Same seed = same randomness = same drawing.',
    'Nom':
        'Name',
    'nom inconnu : {}':
        'unknown name: {}',
    'Nombre':
        'Number',
    'Nombre de courbes superposées.':
        'Number of overlaid curves.',
    'Nombre de formes empilées.':
        'Number of stacked shapes.',
    'Nombre de gouttes sur chaque forme choisie.':
        'Number of drops on each chosen shape.',
    'Nombre de lignes à essayer (×100).':
        'Number of lines to try (×100).',
    'Nombre de niveaux de gris.':
        'Number of grey levels.',
    'Nombre de passages tracés.':
        'Number of passes drawn.',
    'Nombre de points (environ, avec LBG). Ils se concentrent dans les zones sombres.':
        'Number of points (approximate with LBG). They gather in dark areas.',
    'Nombre de rectangles de la mosaïque.':
        'Number of rectangles in the mosaic.',
    'non':
        'no',
    'Nouveau document : ouvre un dessin SVG, recentré sur la feuille.':
        'New document: opens an SVG drawing, re-centered on the sheet.',
    'Nouveau projet':
        'New project',
    'Nouveau tirage':
        'New draw',
    'Nouveau…':
        'New…',
    'Nœud 3 : 2':
        '3 : 2 knot',
    'Objet':
        'Object',
    'Objet 3D':
        '3D object',
    "Objet 3D envoyé dans l'Édition SVG : ses faces sont des formes (modes Union / Ombre) et des surfaces (mode Hachures).":
        '3D object sent to SVG Editing: its faces are shapes (Union / Shadow modes) and surfaces (Hatching mode).',
    'Objet inconnu.':
        'Unknown object.',
    'Ombre':
        'Shadow',
    'Ombre des formes choisies (remplace leur ombre).':
        'Shadow of the chosen shapes (replaces their shadow).',
    'Ombre portée':
        'Drop shadow',
    'Ombre vidée':
        'Shadow emptied',
    'Ombres':
        'Shadows',
    'Onglet {}':
        'Tab {}',
    'Optimisation du parcours':
        'Path optimisation',
    'Opération':
        'Operation',
    "Opération d'assemblage inconnue.":
        'Unknown assembly operation.',
    'Opération inconnue.':
        'Unknown operation.',
    'Ordre':
        'Order',
    'Ordre des calques':
        'Layer order',
    'Organique':
        'Organic',
    'Orientation':
        'Orientation',
    'Orientation des carrés et des triangles.':
        'Orientation of the squares and triangles.',
    'Orientation des hachures.':
        'Orientation of the hatching.',
    'Orientation des lignes : 0° horizontales, 90° verticales.':
        'Line orientation: 0° horizontal, 90° vertical.',
    'Orientation des traits sur la feuille (0° : horizontaux, 90° : verticaux).':
        'Orientation of the lines on the sheet (0°: horizontal, 90°: vertical).',
    'Orientation inconnue : {}':
        'Unknown orientation: {}',
    'Orientation inconnue : {} (portrait ou landscape)':
        'Unknown orientation: {} (portrait or landscape)',
    'Orienter':
        'Orient',
    'Origine':
        'Origin',
    'Oscillations horizontales.':
        'Horizontal oscillations.',
    'Oscillations verticales.':
        'Vertical oscillations.',
    'oui':
        'yes',
    'Outil : glisser une goutte pour la faire couler ailleurs le long de son contour.':
        'Tool: drag a drop to make it run somewhere else along its outline.',
    'Outil de la souris':
        'Mouse tool',
    "Outil Guide : glisser dans l'aperçu pour tracer une courbe directrice.":
        'Guide tool: drag in the preview to draw a guide curve.',
    "Outil Sélection : choisissez des formes (orange), puis « Ajouter les gouttes » : elles coulent des contours, placées au hasard. L'outil « Déplacer les gouttes » les fait glisser le long de leur contour.":
        'Selection tool: choose shapes (orange), then “Add the drops”: they run from the outlines, placed at random. The “Move the drops” tool slides them along their outline.',
    "Outil Sélection : cliquez dans des formes fermées pour les choisir (orange), cliquez à nouveau pour les retirer. Les contours à l'intérieur d'une forme sont ses trous : ils ne sont pas choisis avec elle (un clic dans un trou le choisit seul). « Unir » fusionne les formes : les morceaux de contour qui se croisent à l'intérieur sont supprimés.":
        'Selection tool: click inside closed shapes to choose them (orange), click again to remove them. The outlines inside a shape are its holes: they are not chosen with it (a click inside a hole chooses it alone). “Join” merges the shapes: outline pieces crossing inside are removed.',
    "Outil Sélection : cliquez dans des formes pour les choisir (orange), à nouveau pour les retirer ; les trous d'une forme ne sont pas choisis avec elle. Une forme est un tracé fermé, ou une surface entièrement entourée de traits (dessin au trait, export STL). L'ombre est le contour de la forme décalé, sans la partie cachée par la forme ; on peut la hachurer (plus bas).":
        "Selection tool: click inside shapes to choose them (orange), again to remove them; a shape's holes are not chosen with it. A shape is a closed path, or a surface fully surrounded by lines (line drawing, STL export). The shadow is the shape's outline offset, without the part hidden by the shape; it can be hatched (below).",
    "Outil Sélection : cliquez sur une surface dans l'aperçu pour la sélectionner (bleu) ; cliquez à nouveau pour la retirer.":
        'Selection tool: click a surface in the preview to select it (blue); click again to remove it.',
    'Ouverture des SVG':
        'Opening the SVGs',
    'Ouverture du SVG':
        'Opening the SVG',
    'Ouvre le dossier du projet dans le Finder.':
        'Opens the project folder in the Finder.',
    'Ouvre un autre projet (⇧⌘O).':
        'Opens another project (⇧⌘O).',
    "Ouvrez d'abord un fichier STL.":
        'Open an STL file first.',
    'Ouvrez une image pour commencer (ou glissez-la dans la fenêtre).':
        'Open an image to start (or drop it onto the window).',
    'Ouvrir un GCODE…':
        'Open a GCODE…',
    'Ouvrir un projet':
        'Open a project',
    'Ouvrir un projet…':
        'Open a project…',
    'Ouvrir un STL…':
        'Open an STL…',
    'Ouvrir un SVG…':
        'Open an SVG…',
    'Ouvrir une image':
        'Open an image',
    'Ouvrir une image…':
        'Open an image…',
    'Ouvrir une photo (⌘O), copiée dans le dossier du projet. Vous pouvez aussi la glisser dans la fenêtre.':
        'Open a photo (⌘O), copied into the project folder. You can also drop it onto the window.',
    'Ouvrir…':
        'Open…',
    'Où attend la tête pendant le changement de stylo.':
        'Where the head waits during the pen change.',
    'Où commence chaque forme.':
        'Where each shape starts.',
    'Où partent les lignes.':
        'Where the lines start.',
    'Où se trouve le zéro de la machine par rapport à la feuille.':
        "Where the machine's zero is relative to the sheet.",
    'Papillon':
        'Butterfly',
    "Part de l'encre de l'image à reproduire : plus haut = plus de traits, les gris clairs finissent par être dessinés aussi.":
        "Share of the image's ink to reproduce: higher = more strokes, light greys end up drawn too.",
    'Part de la page occupée.':
        'Share of the page used.',
    "Partir d'un exemple, puis tout modifier.":
        'Start from an example, then change everything.',
    'Pas':
        'Step',
    'Pas de lever de stylo entre deux traits bout à bout.':
        'No pen lift between two lines end to end.',
    'Pas de phase':
        'Phase step',
    'Pas de place pour le dessin : marge trop grande pour ce format, ou surface de travail hors de la feuille.':
        'No room for the drawing: margin too large for this format, or work area outside the sheet.',
    'Pas de surprise pour : {}':
        'No surprise for: {}',
    'Pas encore de {} à reprendre.':
        'No {} to reuse yet.',
    'Passage en {}':
        'Switching to {}',
    'Passes de répartition : plus il y en a, plus les points sont régulièrement espacés. 0 = semis brut (Lloyd).':
        'Spreading passes: the more, the more evenly spaced the points. 0 = raw seeding (Lloyd).',
    'Pause':
        'Pause',
    'Pause stylo':
        'Pen pause',
    'Paysage':
        'Landscape',
    'paysage':
        'landscape',
    'Pendant le glissé, toutes les arêtes sont montrées ; au relâchement, les lignes cachées sont retirées.':
        'While dragging, every edge is shown; on release, hidden lines are removed.',
    'Pendules (fréquences)':
        'Pendulums (frequencies)',
    'Pentagones dérivants':
        'Drifting pentagons',
    'Perspective':
        'Perspective',
    'Phase 1':
        'Phase 1',
    'Phase 2':
        'Phase 2',
    'Phase 3':
        'Phase 3',
    'Phase 4':
        'Phase 4',
    'Phases':
        'Phases',
    'Photo':
        'Photo',
    'Pivote à gauche / à droite (3D).':
        'Turns left / right (3D).',
    'Place des gouttes au hasard sur les formes choisies (remplace leurs gouttes).':
        'Places drops at random on the chosen shapes (replaces their drops).',
    'Placement':
        'Placement',
    'Placement dans la surface de travail':
        'Placing in the work area',
    'Placement de la création':
        'Creation placement',
    'Placement du SVG':
        'SVG placement',
    'Placement inconnu : {}':
        'Unknown placement: {}',
    'Pleine page':
        'Full page',
    "Plus de zones : toute l'image avec les mêmes réglages.":
        'No more zones: the whole image with the same settings.',
    "Plus haut : seules les zones sûres restent. Plus bas : le sujet s'étend.":
        'Higher: only the sure areas remain. Lower: the subject grows.',
    'Pointillisme':
        'Stippling',
    'Pointillisme adaptatif':
        'Adaptive stippling',
    'Pointillisme {} : {}, {} points':
        'Stippling {}: {}, {} points',
    'Points':
        'Points',
    'Polygone':
        'Polygon',
    'Polygone régulier, ou un dessin SVG de votre choix.':
        'Regular polygon, or an SVG drawing of your choice.',
    'Portrait':
        'Portrait',
    'portrait':
        'portrait',
    'Position':
        'Position',
    "Position de la feuille par rapport à l'origine de la machine.":
        "Position of the sheet relative to the machine's origin.",
    'Position du centre du SVG, depuis le bord gauche de la feuille.':
        "Position of the SVG's center, from the left edge of the sheet.",
    'Position du centre du SVG, depuis le haut de la feuille.':
        "Position of the SVG's center, from the top of the sheet.",
    'Position X':
        'X position',
    'Position Y':
        'Y position',
    'Postérisation':
        'Posterisation',
    'Progression':
        'Progress',
    'Progression du tracé':
        'Plot progress',
    'Projection':
        'Projection',
    'Projet':
        'Project',
    'Projet : {}':
        'Project: {}',
    'Projet AAD2027 (*.AAD *.aad *.eatyone)':
        'AAD2027 project (*.AAD *.aad *.eatyone)',
    'Projet enregistré : {}':
        'Project saved: {}',
    'Projet existant':
        'Existing project',
    'Projet introuvable':
        'Project not found',
    'Projet non enregistré':
        'Project not saved',
    'Projet non enregistré.':
        'Project not saved.',
    'Projet ouvert : {}':
        'Project opened: {}',
    'Projet « {} » créé dans {}.\nOuvrez une image (onglet Image), un SVG, un STL, ou lancez une création.':
        'Project “{}” created in {}.\nOpen an image (Image tab), an SVG, an STL, or start a creation.',
    'Préférence pour continuer dans la même direction : traits plus fluides.':
        'Preference for continuing in the same direction: smoother strokes.',
    'Prévisualisation du GCODE':
        'GCODE preview',
    "Prévisualiser n'importe quel fichier GCODE.":
        'Preview any GCODE file.',
    'Périodes':
        'Periods',
    'Quart de tour à droite.':
        'Quarter turn right.',
    'Quart de tour à gauche.':
        'Quarter turn left.',
    'Quitter':
        'Quit',
    'Rayon (du cercle, ou du cercle qui entoure la forme) dans les zones claires.':
        'Radius (of the circle, or of the circle around the shape) in light areas.',
    'Rayon (du cercle, ou du cercle qui entoure la forme) dans les zones sombres.':
        'Radius (of the circle, or of the circle around the shape) in dark areas.',
    'Rayon coins':
        'Corner radius',
    'Rayon de base (unités de page, 800 = largeur).':
        'Base radius (page units, 800 = width).',
    "Rayon de l'anneau fixe.":
        'Radius of the fixed ring.',
    'Rayon de la roue qui roule. R et r décident du nombre de boucles.':
        'Radius of the rolling wheel. R and r decide the number of loops.',
    'Rayon des coins':
        'Corner radius',
    'Rayon max':
        'Max radius',
    'Rayon min':
        'Min radius',
    "Recadrage trop petit ou hors de l'image.":
        'Crop too small or outside the image.',
    'Recadrage trop petit.':
        'Crop too small.',
    'Recadrer':
        'Crop',
    'Rectangle':
        'Rectangle',
    'Rectangle : cadre droit autour du dessin. Contour du dessin : suit la silhouette, à distance constante.':
        'Rectangle: straight frame around the drawing. Drawing outline: follows the silhouette, at a constant distance.',
    'Rectangle arrondi':
        'Rounded rectangle',
    'Rectangle trop petit : tracez la zone à garder.':
        'Rectangle too small: draw the area to keep.',
    'Rectangle {} : {}°':
        'Rectangle {}: {}°',
    'Relier les hachures (zigzag)':
        'Join the hatching (zigzag)',
    "Remet l'image au centre de la feuille.":
        'Puts the image back in the center of the sheet.',
    'Remet la création au centre.':
        'Puts the creation back in the center.',
    'Remet le dessin au centre de la feuille.':
        'Puts the drawing back in the center of the sheet.',
    'Remet le SVG au centre de la feuille.':
        'Puts the SVG back in the center of the sheet.',
    'Remet les réglages du Sketch à leurs valeurs par défaut.':
        'Resets the Sketch settings to their default values.',
    'Remplir en flux':
        'Fill along the flow',
    'Remplir la page':
        'Fill the page',
    'Remplir les faces visibles':
        'Fill the visible faces',
    'Remplissage':
        'Fill',
    'Remplissage des faces':
        'Face filling',
    "Remplit l'intérieur des formes choisies avec les réglages de hachures du mode Hachures.":
        "Fills the inside of the chosen shapes with the Hatching mode's settings.",
    "Remplit l'ombre des formes choisies avec les réglages de hachures du mode Hachures (écart, angle, marge, croisillons). Elles suivent l'ombre quand on change sa distance ou son orientation.":
        "Fills the shadow of the chosen shapes with the Hatching mode's settings (spacing, angle, margin, cross-hatching). It follows the shadow when its distance or orientation changes.",
    'Remplit la feuille (marges comprises), centré.':
        'Fills the sheet (margins included), centered.',
    'Remplit les formes choisies (remplace leur ancien remplissage).':
        'Fills the chosen shapes (replaces their previous fill).',
    'Remplit les surfaces sélectionnées avec ces réglages (remplace leur ancien remplissage).':
        'Fills the selected surfaces with these settings (replaces their previous fill).',
    'Remplit les zones de fond enfermées dans le sujet.':
        'Fills background areas enclosed in the subject.',
    'Rendu':
        'Rendering',
    'Rendu inconnu : {} (choix : {})':
        'Unknown rendering: {} (choices: {})',
    'Reprendre':
        'Reuse',
    'Reprise : {}':
        'Reuse: {}',
    'Repérer le sujet et mettre le fond en blanc.':
        'Find the subject and turn the background white.',
    'Reset':
        'Reset',
    "Reset de l'Édition SVG":
        'Reset of SVG Editing',
    'Retire la dernière zone tracée.':
        'Removes the last zone drawn.',
    'Retire le dernier guide tracé.':
        'Removes the last guide drawn.',
    'Retire les points inutiles (écart maximal toléré).':
        'Removes useless points (maximum allowed deviation).',
    'Retire tous les guides en attente.':
        'Removes all pending guides.',
    'Retirer':
        'Remove',
    'Retirer ce SVG':
        'Remove this SVG',
    "Retirer l'ombre":
        'Remove the shadow',
    "Retour à l'origine à la fin":
        'Return to the origin at the end',
    'Retrait':
        'Inset',
    "Retrait de l'ombre":
        'Removing the shadow',
    'Retrait de la bordure':
        'Removing the border',
    'Retrait des hachures':
        'Removing the hatching',
    'Retrait du SVG':
        'Removing the SVG',
    "Retrouve l'image entière.":
        'Brings back the whole image.',
    "Retrouver les réglages d'une création enregistrée.":
        'Recover the settings of a saved creation.',
    "Revenir à l'image d'origine (filtre et lumière à zéro).":
        'Back to the original image (filter and light at zero).',
    'Rien à annuler.':
        'Nothing to undo.',
    "Rien à assembler : l'opération a tout supprimé.":
        'Nothing to assemble: the operation removed everything.',
    'Rien à dessiner : vérifiez les réglages.':
        'Nothing to draw: check the settings.',
    "Rien à tracer : l'image est trop claire pour ces réglages.":
        'Nothing to draw: the image is too light for these settings.',
    "Rien à tracer : l'opération a tout supprimé.":
        'Nothing to draw: the operation removed everything.',
    'Rien à tracer dans la mosaïque.':
        'Nothing to draw in the mosaic.',
    'Rogner au bord de la page':
        'Clip at the page edge',
    'Rosace extérieure':
        'Outer rosette',
    'Rose fanée':
        'Faded rose',
    'Rotation':
        'Rotation',
    'Rotation (°)':
        'Rotation (°)',
    'Rotation aléatoire':
        'Random rotation',
    "Rotation autour de l'axe vertical de l'objet (Z du STL).":
        "Rotation around the object's vertical axis (STL Z).",
    "Rotation autour de l'axe Y.":
        'Rotation around the Y axis.',
    "Rotation d'un rectangle de la mosaïque":
        'Rotating a rectangle of the mosaic',
    'Rotation dans le plan de la feuille.':
        'Rotation in the plane of the sheet.',
    "Rotation de l'image, sens horaire.":
        'Rotation of the image, clockwise.',
    'Rotation de la forme n° i, en degrés.':
        'Rotation of shape no. i, in degrees.',
    'Rotation du dessin, sens horaire.':
        'Rotation of the drawing, clockwise.',
    'Rotation entre deux répétitions.':
        'Rotation between two repetitions.',
    'Rotation X':
        'X rotation',
    'Rotation Y':
        'Y rotation',
    'Rotation Z':
        'Z rotation',
    'Roue (r)':
        'Wheel (r)',
    "Roue à l'extérieur de l'anneau":
        'Wheel outside the ring',
    'Ruban':
        'Ribbon',
    'Récents (double-clic pour ouvrir) :':
        'Recent (double-click to open):',
    'Réduction':
        'Reduction',
    'Réduit les déplacements stylo levé.':
        'Reduces pen-up moves.',
    "Réduit les formes trop proches pour qu'elles ne se touchent pas (en tenant compte de l'épaisseur du trait).":
        "Shrinks shapes that are too close so they don't touch (taking the line thickness into account).",
    "Réglages d'un SVG…":
        'Settings from an SVG…',
    "Réglages d'une création":
        'Settings of a creation',
    'Réglages de':
        'Settings for',
    'Réglages du Sketch hors des zones remis par défaut.':
        'Sketch settings outside the zones reset to default.',
    'Réglages du Sketch remis par défaut.':
        'Sketch settings reset to default.',
    'Réglages modifiés : regénérez le GCODE.':
        'Settings changed: generate the GCODE again.',
    'Réglages repris de {}':
        'Settings taken from {}',
    'Réglages tirés au hasard : ouvrez une image pour les essayer.':
        'Random settings picked: open an image to try them.',
    'Réinitialiser':
        'Reset',
    'Répartition des tons : > 1 vide les gris moyens, < 1 les remplit.':
        'Tone distribution: > 1 empties the mid-greys, < 1 fills them.',
    'Répétitions':
        'Repetitions',
    "Réunit les calques cochés. Enregistre <nom>_fusion.svg et, pour chaque calque découpé, <nom>_…_apres_booleen.svg dans le dossier de l'image.":
        'Joins the checked layers. Saves <name>_fusion.svg and, for each cut layer, <name>_…_apres_booleen.svg in the image folder.',
    "Réunit les vectorisations cochées en une seule (<projet>_vectorisation.svg), qui sert ensuite à l'Assemblage et au GCODE.":
        'Joins the checked vectorisations into one (<project>_vectorisation.svg), then used by the Assembly and the GCODE.',
    'Rééchantillonne le trait tous les N pixels (0 = aucun).':
        'Resamples the line every N pixels (0 = none).',
    'Réécriture des fichiers en {}':
        'Rewriting the files in {}',
    'sans limite':
        'no limit',
    'Sans recadrage':
        'No crop',
    'Sans superposition (opération booléenne)':
        'No overlap (boolean operation)',
    'Second passage à +90°.':
        'Second pass at +90°.',
    'Section {}':
        'Section {}',
    'Segment max':
        'Max segment',
    'Segment min':
        'Min segment',
    'Seuil':
        'Threshold',
    'Simplification':
        'Simplification',
    'simplification {}, flou {}':
        'simplification {}, blur {}',
    'Simuler le tracé du début à la fin.':
        'Simulate the plot from start to finish.',
    'Sketch':
        'Sketch',
    'Sketch (crayonné)':
        'Sketch (pencil)',
    'Sketch : densité {} %, segments {}–{} mm, {} directions, traits ≤ {} mm':
        'Sketch: density {} %, segments {}–{} mm, {} directions, strokes ≤ {} mm',
    'Sommets':
        'Vertices',
    'Sommets aléatoires':
        'Random vertices',
    'Sortie':
        'Output',
    'Soustraire la zone (aucun chevauchement)':
        'Subtract the area (no overlap)',
    "Soustraire la zone : la surface occupée par un calque (traits + petits espaces entre eux) est retirée des calques placés dessous — aucun chevauchement.\nSoustraire les traits : les calques du dessous s'arrêtent juste avant chaque trait, et peuvent passer entre eux.\nAucune : les calques se superposent.":
        'Subtract the area: the surface taken by a layer (lines + small gaps between them) is removed from the layers below — no overlap.\nSubtract the lines: the layers below stop just before each line, and can pass between them.\nNone: the layers overlap.',
    'Soustraire les traits':
        'Subtract the lines',
    'Spirale':
        'Spiral',
    'Spirale amortie':
        'Damped spiral',
    'Spirales concentriques':
        'Concentric spirals',
    'Spirographe':
        'Spirograph',
    'Spline naturelle':
        'Natural spline',
    'Squircle (coins arrondis)':
        'Squircle (rounded corners)',
    'Squircle : 0 = arrondi en arc de cercle, 100 % = arrondi très progressif.':
        'Squircle: 0 = circular-arc rounding, 100 % = very gradual rounding.',
    "Squircle : part de chaque côté occupée par l'arrondi.":
        'Squircle: share of each side taken by the rounding.',
    'Squircles':
        'Squircles',
    'Squircles en vague':
        'Squircles in a wave',
    'STL {}':
        'STL {}',
    'Stylo':
        'Pen',
    "Stylo (couleur) utilisé pour : {}. Le même réglage sert dans tous les onglets, dans l'aperçu, les SVG et le GCODE.":
        'Pen (colour) used for: {}. The same setting applies in every tab, in the preview, the SVGs and the GCODE.',
    'Stylo (d)':
        'Pen (d)',
    'Stylo : {}':
        'Pen: {}',
    'Stylo baissé':
        'Pen down',
    'Stylo levé':
        'Pen up',
    'Stylo {} ({})':
        'Pen {} ({})',
    'Stylos':
        'Pens',
    "Suit les bords des zones de l'image postérisée (réglages Postérisation / Flou de l'onglet Image).":
        'Follows the edges of the areas of the posterised image (Posterisation / Blur settings in the Image tab).',
    'Sujet détouré':
        'Cut-out subject',
    'Superposer (couches)':
        'Overlay (layers)',
    "Superposer : les vectorisations l'une sur l'autre, découpées.\nMosaïque : l'image découpée en rectangles, chacun avec une des vectorisations cochées, tirée au hasard.":
        'Overlay: the vectorisations on top of each other, cut.\nMosaic: the image cut into rectangles, each with one of the checked vectorisations, drawn at random.',
    'Surface de travail':
        'Work area',
    'Surface de travail du traceur':
        'Plotter work area',
    'Surfaces':
        'Surfaces',
    'Surprise !':
        'Surprise!',
    'SVG : ':
        'SVG: ',
    'SVG : contours':
        'SVG: outlines',
    'SVG : hachures des formes':
        'SVG: shape hatching',
    'SVG : hachures des ombres':
        'SVG: shadow hatching',
    'SVG : ombres (contours)':
        'SVG: shadows (outlines)',
    'SVG du document. Celui qui est choisi (objet actif) est déplacé, tourné ou redimensionné ; un clic avec les outils Déplacer, Rotation ou Taille le choisit aussi.':
        'SVGs of the document. The chosen one (active object) is moved, rotated or resized; a click with the Move, Rotation or Size tools also chooses it.',
    'SVG enregistré : {}':
        'SVG saved: {}',
    'SVG extrudé {} ({} mm)':
        'Extruded SVG {} ({} mm)',
    'SVG hachuré':
        'Hatched SVG',
    'SVG personnalisé':
        'Custom SVG',
    'SVG à ajouter':
        'SVG to add',
    'SVG à convertir en GCODE':
        'SVG to convert to GCODE',
    'SVG à extruder':
        'SVG to extrude',
    'SVG à éditer':
        'SVG to edit',
    'SVG édité':
        'Edited SVG',
    'syntaxe incorrecte : « {} »':
        'incorrect syntax: “{}”',
    'Sélection':
        'Selection',
    "Sélectionnez d'abord des formes fermées (clic dans l'aperçu).":
        'Select closed shapes first (click in the preview).',
    "Sélectionnez d'abord des surfaces (clic dans l'aperçu).":
        'Select surfaces first (click in the preview).',
    'Taille':
        'Size',
    'Taille (100 % : ajustée à la feuille).':
        'Size (100 %: fitted to the sheet).',
    'Taille 100 %, sans rotation, centrée.':
        'Size 100 %, no rotation, centered.',
    "Taille d'origine":
        'Original size',
    "Taille de l'image sur la feuille : 100 % = ajustée à la feuille (marges comprises).":
        'Size of the image on the sheet: 100 % = fitted to the sheet (margins included).',
    'Taille de la feuille. Le dessin y est agrandi au maximum, avec une marge de 10 mm.':
        'Sheet size. The drawing is enlarged to the maximum, with a 10 mm margin.',
    'Taille de la forme n° i (ajoutée au rayon min).':
        'Size of shape no. i (added to the min radius).',
    'Taille des tourbillons : petit = grandes courbes, grand = détails serrés.':
        'Size of the swirls: small = large curves, large = tight details.',
    'Taille et place':
        'Size and position',
    'Taille max':
        'Max size',
    'Taille min':
        'Min size',
    'Tailles':
        'Sizes',
    'Tailles : equal ou random.':
        'Sizes: equal or random.',
    'tailles au hasard':
        'random sizes',
    'tailles égales':
        'equal sizes',
    'Temps de balancement tracé.':
        'Swing time drawn.',
    'Temps laissé au servo pour baisser / lever le stylo (G4).':
        'Time given to the servo to lower / lift the pen (G4).',
    'Termine le guide en segments en cours (comme un double-clic ou Entrée).':
        'Finishes the segment guide in progress (like a double-click or Enter).',
    'Terminer le guide':
        'Finish the guide',
    'Tire au hasard des réglages pour ce style, puis calcule.':
        'Picks random settings for this style, then computes.',
    'Tire au hasard un style (hachures, crayon libre, géométrique, griffonné…) et calcule le Sketch.':
        'Picks a random style (hatching, free pencil, geometric, scribbled…) and computes the Sketch.',
    'Tire au hasard une méthode, un rendu (formes, trait continu, Voronoï, Delaunay…) et leurs réglages, puis calcule.':
        'Picks a random method, rendering (shapes, continuous line, Voronoi, Delaunay…) and their settings, then computes.',
    'Tissage':
        'Weaving',
    'Topographie':
        'Topography',
    'Torsion':
        'Twist',
    'Tourbillon':
        'Whirlpool',
    'Tourbillons':
        'Swirls',
    'Tout':
        'All',
    'Tout annuler':
        'Undo everything',
    'Tout droit':
        'Straight on',
    'Tout désélectionner':
        'Deselect all',
    'Toute la silhouette du sujet détouré':
        'The whole silhouette of the cut-out subject',
    'Toutes':
        'All',
    'Tracer dans les deux sens':
        'Draw both ways',
    'Tracer des lignes parallèles orientées.':
        'Draw oriented parallel lines.',
    'Tracer le bord des rectangles':
        'Draw the edge of the rectangles',
    'Tracer le cadre de la feuille':
        'Draw the sheet frame',
    'Tracer le contour':
        'Trace the outline',
    'Tracer le rectangle à garder.':
        'Draw the rectangle to keep.',
    'Tracer une spirale depuis le centre.':
        'Draw a spiral from the center.',
    "Tracez d'abord au moins un guide (outil Guide) dans les surfaces choisies.":
        'Draw at least one guide first (Guide tool) in the chosen surfaces.',
    "Tracez d'abord au moins un guide dans les surfaces choisies.":
        'Draw at least one guide in the chosen surfaces first.',
    "Tracez le rectangle de l'image à garder.":
        'Draw the rectangle of the image to keep.',
    "Tracez un guide à main levée dans une surface (glisser). Recommencez pour en ajouter d'autres, puis sélectionnez les surfaces (outil Sélection) et « Remplir en flux ».":
        'Draw a guide freehand in a surface (drag). Repeat to add more, then select the surfaces (Selection tool) and “Fill along the flow”.',
    'Trait continu':
        'Continuous line',
    'trait continu (TSP)':
        'continuous line (TSP)',
    'Trait max':
        'Max stroke',
    "Traits orientés dans les faces visibles de l'objet, à espacement aléatoire (rendu « code-barre »).":
        'Oriented lines in the visible faces of the object, with random spacing (“barcode” look).',
    'Transformation du SVG':
        'SVG transformation',
    'Triangulation':
        'Triangulation',
    'triangulation de Delaunay':
        'Delaunay triangulation',
    'Tunnel':
        'Tunnel',
    'Turbulence':
        'Turbulence',
    'Type':
        'Type',
    'Type de vectorisation':
        'Vectorisation type',
    'Téléchargement du modèle incomplet.':
        'Model download incomplete.',
    'Téléchargement du modèle puis détourage':
        'Downloading the model, then cutting out',
    'Tête laissée sur place':
        'Head left in place',
    "Tête ramenée à l'origine":
        'Head brought back to the origin',
    'Un dessin au hasard avec ce générateur.':
        'A random drawing with this generator.',
    'Un dessin SVG transformé en objet 3D : ses formes fermées deviennent des volumes (les trous restent des trous), ses tracés ouverts des parois. Il se manipule ensuite comme un STL.':
        'An SVG drawing turned into a 3D object: its closed shapes become solids (holes stay holes), its open paths become walls. It is then handled like an STL.',
    'Un léger désaccord (ex. 2,005 au lieu de 2) fait tourner la figure.':
        'A slight detuning (e.g. 2.005 instead of 2) makes the figure rotate.',
    'Un objet 3D (fichier .stl), copié dans le dossier du projet. Vous pouvez aussi le glisser dans la fenêtre.':
        'A 3D object (.stl file), copied into the project folder. You can also drop it onto the window.',
    'Un seul trait, en spirale depuis le centre ou en lignes parallèles, qui ondule plus fort dans les zones sombres.':
        'A single line, spiralling from the center or in parallel lines, that waves more strongly in dark areas.',
    "Un stylo (une couleur) par élément. Le SVG de la fusion a un calque par stylo, dans sa couleur ; le GCODE trace stylo 1, puis s'arrête pour changer de stylo avant le 2, etc.":
        'One pen (one colour) per element. The merged SVG has one layer per pen, in its colour; the GCODE plots pen 1, then stops to change pens before pen 2, etc.',
    'un SVG ouvert (onglet Édition SVG)':
        'an open SVG (SVG Editing tab)',
    "Un trait s'arrête quand ce qu'il traverse devient plus clair que son départ de plus de ce pourcentage : bas = traits courts et fidèles.":
        'A stroke stops when what it crosses gets lighter than its start by more than this percentage: low = short, faithful strokes.',
    'une création (onglet Création)':
        'a creation (Creation tab)',
    'une vectorisation (onglet Vectorisation)':
        'a vectorisation (Vectorisation tab)',
    'Union de formes':
        'Shape union',
    'Union des formes':
        'Shape union',
    'Unir la sélection':
        'Join the selection',
    'valeur non autorisée dans « {} »':
        'value not allowed in “{}”',
    'Variation d':
        'd variation',
    'Vecteurs max':
        'Max vectors',
    'Vectorisation':
        'Vectorisation',
    'Vectorisation après booléen':
        'Vectorisation after boolean',
    'Vent':
        'Wind',
    "Vide l'Édition SVG : SVG ouverts, sélections, hachures, ombres, guides, bordure et historique. Les fichiers déjà enregistrés dans le projet ne sont pas effacés.":
        'Empties SVG Editing: open SVGs, selections, hatching, shadows, guides, border and history. Files already saved in the project are not deleted.',
    'Vider':
        'Empty',
    'Vider la sélection.':
        'Empty the selection.',
    'Vides (contour seul)':
        'Empty (outline only)',
    "Vides : le contour de la forme. Hachurés : contour + hachures, tracés d'un seul trait.":
        'Empty: the outline of the shape. Hatched: outline + hatching, drawn in one stroke.',
    'Virage hachures':
        'Hatching turn',
    'Virage max':
        'Max turn',
    'Virage maximal des hachures : 0° = hachures bien droites.':
        'Maximum turn of the hatching: 0° = perfectly straight hatching.',
    'Vitesse de la simulation par rapport à la durée réelle estimée.':
        'Speed of the simulation compared with the estimated real duration.',
    'Vitesse des déplacements stylo levé.':
        'Speed of pen-up moves.',
    'Vitesse simul.':
        'Sim. speed',
    'Vitesse stylo baissé (F).':
        'Speed with the pen down (F).',
    'Vitesse tracé':
        'Drawing speed',
    'Vitesse à vide':
        'Travel speed',
    'Voir Départ min. Un intervalle étroit donne des hachures dans une direction.':
        'See Min start. A narrow range gives hatching in one direction.',
    'Voronoï':
        'Voronoi',
    'Vortex triangulaire':
        'Triangular vortex',
    'Vous réglez HORS DES ZONES : les curseurs grisés sont communs aux deux.':
        'You are setting OUTSIDE THE ZONES: greyed sliders are shared by both.',
    "Vue d'ensemble":
        'Overview',
    'Vue de dessus.':
        'Top view.',
    'Vue de droite.':
        'Right view.',
    "Vue de face (l'axe Z du STL vers le haut).":
        "Front view (the STL's Z axis up).",
    'Vue de trois quarts, de haut.':
        'Three-quarter view, from above.',
    'X {}  Y {} mm':
        'X {}  Y {} mm',
    'X — pendule 1':
        'X — pendulum 1',
    'X — pendule 2':
        'X — pendulum 2',
    'Y — pendule 1':
        'Y — pendulum 1',
    'Y — pendule 2':
        'Y — pendulum 2',
    'Zone : avec un fond détouré, tout le sujet compte dans la vectorisation, même ses parties blanches (pour les calques placés sous la vectorisation).':
        'Area: with a cut-out background, the whole subject counts in the vectorisation, even its white parts (for the layers placed under the vectorisation).',
    'Zone : les espaces entre traits plus petits que cette valeur sont comptés dans la zone.':
        'Area: gaps between lines smaller than this value count as part of the area.',
    'Zone de détail':
        'Detail zone',
    'Zone de détail : le sujet détouré ({} morceau{}).':
        'Detail zone: the cut-out subject ({0} piece(s)).',
    'Zone trop petite.':
        'Zone too small.',
    'Zones de détail':
        'Detail zones',
    'Zoom arrière':
        'Zoom out',
    'Zoom avant':
        'Zoom in',
    "{}   ·   stylo {} mm   ·   zoom {} %   (double-clic : vue d'ensemble)":
        '{}   ·   pen {} mm   ·   zoom {} %   (double-click: overview)',
    '{}  ({} × {} mm)':
        '{}  ({} × {} mm)',
    '{}  ·  {} × {} mm':
        '{}  ·  {} × {} mm',
    '{} ({} {}) : {} tracés, {} points\n→ {}':
        '{} ({} {}): {} paths, {} points\n→ {}',
    '{} / {} mm':
        '{} / {} mm',
    '{} / {} · {} / {} mouvements':
        '{} / {} · {} / {} moves',
    '{} : aucun mouvement trouvé.':
        '{}: no movement found.',
    '{} : réglage commun aux zones':
        '{}: setting shared by the zones',
    "{} : {} facettes, copié dans le projet. Glissez l'objet pour l'orienter, puis « Exporter en SVG ».":
        '{}: {} facets, copied into the project. Drag the object to orient it, then “Export as SVG”.',
    '{} : écart {}, amplitude {}, vagues ×{}':
        '{}: spacing {}, amplitude {}, waves ×{}',
    '{} chargée ({}×{})':
        '{} loaded ({}×{})',
    '{} copie':
        '{} copy',
    '{} extrudé':
        '{} extruded',
    "{} extrudé sur {} mm : {} facettes. Glissez l'objet pour l'orienter, puis « Exporter en SVG ».":
        '{} extruded by {} mm: {} facets. Drag the object to orient it, then “Export as SVG”.',
    '{} forme{} sélectionnée{}':
        '{0} shape{1} selected',
    '{} GCODE exporté(s) dans {} :\n':
        '{} GCODE(s) exported to {}:\n',
    '{} guide{} en attente':
        '{} guide{} pending',
    '{} IL':
        '{} EV',
    '{} mm':
        '{} mm',
    '{} mm/min':
        '{} mm/min',
    '{} ms':
        '{} ms',
    "{} n'est pas un fichier STL lisible.":
        '{} is not a readable STL file.',
    "{} n'est pas un projet AAD2027 lisible.":
        '{} is not a readable AAD2027 project.',
    "{} n'est pas un projet AAD2027.":
        '{} is not an AAD2027 project.',
    "{} n'existe plus.":
        '{} no longer exists.',
    '{} passe{}':
        '{0} pass(es)',
    '{} points':
        '{} points',
    '{} px':
        '{} px',
    '{} surface{} sélectionnée{}':
        '{0} surface{1} selected',
    '{} SVG':
        '{} SVG',
    '{} SVG exporté(s) dans {} :\n':
        '{} SVG(s) exported to {}:\n',
    '{} SVG mis à jour (épaisseur {} mm, cadre {}).':
        '{} SVG updated (thickness {} mm, frame {}).',
    '{} SVG → {}':
        '{} SVG → {}',
    '{} zone{} de détail, pour toutes les vectorisations.':
        '{} detail zone{}, for every vectorisation.',
    '{} {} — {} × {} mm':
        '{} {} — {} × {} mm',
    '{} | placement : taille {} %, rotation X {}° Y {}° Z {}°, perspective {}, décalage {} × {} mm':
        '{} | placement: size {} %, rotation X {}° Y {}° Z {}°, perspective {}, offset {} × {} mm',
    '{} · rotation {}/{}/{}° · arêtes vives > {}°':
        '{} · rotation {}/{}/{}° · sharp edges > {}°',
    '{} · {} facettes':
        '{} · {} facets',
    '{} · {} × {} mm sur {} · {} formes · {} surfaces · {} hachurée(s)':
        '{} · {} × {} mm on {} · {} shapes · {} surfaces · {} hatched',
    '{} × {} mm':
        '{} × {} mm',
    "À l'extérieur":
        'Outside',
    "À l'intérieur":
        'Inside',
    'À la souris : glissez sur un rectangle de la mosaïque pour le tourner autour de son centre ; il passe alors au-dessus des autres.':
        'With the mouse: drag on a rectangle of the mosaic to turn it around its center; it then goes above the others.',
    'à venir':
        'to come',
    'Écart':
        'Spacing',
    'Écart entre deux lignes dans les zones claires.':
        'Spacing between two lines in light areas.',
    'Écart entre deux lignes dans les zones les plus sombres.':
        'Spacing between two lines in the darkest areas.',
    'Écart entre le dessin et la bordure, de 0 à 100 mm. Une bordure déjà en place est mise à jour en direct. Avec « Ajuster », le SVG est réduit pour que la bordure tienne dans les marges.':
        'Gap between the drawing and the border, from 0 to 100 mm. A border already in place is updated live. With “Fit”, the SVG is shrunk so the border fits within the margins.',
    "Écart entre les hachures de l'ombre.":
        "Spacing of the shadow's hatching.",
    'Écart hachures':
        'Hatch spacing',
    'Écart max':
        'Max spacing',
    'Écart min':
        'Min spacing',
    'Écart minimal entre deux vectorisations.':
        'Minimum gap between two vectorisations.',
    "Écart minimal entre les deux encres (en plus de l'épaisseur du stylo).":
        'Minimum gap between the two inks (on top of the pen thickness).',
    'Écart moyen entre deux traits : plus petit = plus dense.':
        'Average spacing between two lines: smaller = denser.',
    'Écart toléré':
        'Allowed deviation',
    'écart {}–{} mm':
        'spacing {}–{} mm',
    'Échelle':
        'Scale',
    'Éclaircissement sous chaque trait : fort = traits moins superposés, image plus claire ; faible = les zones sombres sont repassées plusieurs fois.':
        'Lightening under each stroke: strong = fewer overlapping strokes, lighter image; weak = dark areas are gone over several times.',
    "Éclaircit ou assombrit toute l'image.":
        'Lightens or darkens the whole image.',
    "Écrit un .gcode à côté de chaque SVG coché, dans le dossier de l'image.":
        'Writes a .gcode next to each checked SVG, in the image folder.',
    'Édition':
        'Edit',
    'Édition SVG':
        'SVG Editing',
    'Édition SVG vidée.':
        'SVG Editing emptied.',
    'Égales':
        'Equal',
    'Égales : tous les rectangles ont la même surface.\nAu hasard : grands et petits rectangles mélangés.':
        'Equal: all rectangles have the same area.\nRandom: large and small rectangles mixed.',
    'Élargit (+) ou resserre (−) le sujet, pour retirer un liseré de fond.':
        'Widens (+) or tightens (−) the subject, to remove a fringe of background.',
    "Élargit les vagues (×1 = vagues d'origine, très serrées).":
        'Widens the waves (×1 = original waves, very tight).',
    'Élément inconnu : {}':
        'Unknown element: {}',
    'élément non autorisé dans « {} »':
        'element not allowed in “{}”',
    'Éléments':
        'Elements',
    'Épaisseur':
        'Thickness',
    "Épaisseur de l'extrusion, à l'échelle du SVG (en mm).":
        "Extrusion thickness, at the SVG's scale (in mm).",
    'Épaisseur du trait':
        'Line thickness',
    "Épaisseur du trait dans l'aperçu et les SVG (0,1 à 15 mm).":
        'Line thickness in the preview and the SVGs (0.1 to 15 mm).',
    "Épitrochoïde : la roue tourne autour de l'anneau.":
        'Epitrochoid: the wheel turns around the ring.',
    'Étendue':
        'Extent',
    'Étire la figure à la proportion de la feuille.':
        "Stretches the figure to the sheet's proportions.",
    'Étoile':
        'Star',
    '— aucun (onglet Édition SVG)':
        '— none (SVG Editing tab)',
    '— aucune (onglet Création)':
        '— none (Creation tab)',
    '— aucune (onglet Vectorisation)':
        '— none (Vectorisation tab)',
    '— choisir un modèle —':
        '— choose a preset —',
    '— cochez au moins deux calques':
        '— check at least two layers',
    '• {} : rien à tracer.':
        '• {}: nothing to plot.',
    '⏸ Pause':
        '⏸ Pause',
    '■ Carrés':
        '■ Squares',
    '▲ Triangles':
        '▲ Triangles',
    '△ Triangulation (Delaunay)':
        '△ Triangulation (Delaunay)',
    '▶ Lecture':
        '▶ Play',
    '● Cercles':
        '● Circles',
    '✓ {} SVG':
        '✓ {} SVG',
    '⬡ Voronoï (arêtes)':
        '⬡ Voronoi (edges)',
    '⬢ Cellules de Voronoï':
        '⬢ Voronoi cells',
    '〰 Trait continu (TSP)':
        '〰 Continuous line (TSP)',
    'noir':
        'black',
    'bleu':
        'blue',
    'rouge':
        'red',
    'vert':
        'green',
    'orange':
        'orange',
    'violet':
        'purple',
    'marron':
        'brown',
    'gris':
        'grey',
    'cercles':
        'circles',
    'triangles':
        'triangles',
    'contours':
        'outlines',
    "Ombre de l'objet 3D":
        '3D object shadow',
    'Quantité':
        'Quantity',
    'Aucune (ordre du dessin)':
        'None (drawing order)',
    'Bas gauche (Y vers le haut)':
        'Bottom left (Y up)',
    'Haut gauche (Y vers le bas)':
        'Top left (Y down)',
    'Centre de la feuille (Y vers le haut)':
        'Center of the sheet (Y up)',
    'Poussée (plus proche voisin + 2-opt)':
        'Thorough (nearest neighbour + 2-opt)',
    'Rapide (plus proche voisin)':
        'Fast (nearest neighbour)',
    'Création › Vectorisation':
        'Creation › Vectorisation',
    'Vectorisation › Création':
        'Vectorisation › Creation',
    'hachures des formes':
        'shape hatching',
    'hachures des ombres':
        'shadow hatching',
    'ombres (contours)':
        'shadows (outlines)',
    'i = 0…n−1 · n = quantité · t = i/(n−1) · w × h = page · sin cos sqrt log pow abs':
        'i = 0…n−1 · n = quantity · t = i/(n−1) · w × h = page · sin cos sqrt log pow abs',
    'Interface en français.':
        'Interface in French.',
    'i = 0…n−1 · n = quantité · t = i/(n−1) · w × h = page · sin cos sqrt log pow abs random noise… · ^ = puissance · 7i = 7×i':
        'i = 0…n−1 · n = quantity · t = i/(n−1) · w × h = page · sin cos sqrt log pow abs random noise… · ^ = power · 7i = 7×i',
    'Formes : une forme à chaque point (carrés et triangles inscrits dans le cercle).\nTrait continu : un seul trait passe par tous les points (problème du voyageur de commerce) — aucun lever de stylo.\nVoronoï : les frontières entre points ; cellules : chaque cellule séparée.\nDelaunay : les triangles qui relient les points voisins.':
        'Shapes: one shape at each point (squares and triangles inscribed in the circle).\nContinuous line: a single line goes through every point (travelling salesman problem) — no pen lift.\nVoronoi: the boundaries between points; cells: each cell separate.\nDelaunay: the triangles joining neighbouring points.',
    "Glisser pour faire tourner l'objet (horizontalement : autour de la verticale ; verticalement : il bascule).":
        'Drag to rotate the object (horizontally: around the vertical; vertically: it tips over).',
    'pas encore calculé':
        'not computed yet',
    'création':
        'creation',
    'vectorisation':
        'vectorisation',
    'fusion':
        'merge',
    'Union':
        'Union',
    'aucun':
        'none',
    'aucune':
        'none',
    'Aucun':
        'None',
}
