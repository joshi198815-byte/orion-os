#include "applauncher.h"

#include <QDir>
#include <QFileInfo>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPair>
#include <QProcess>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStandardPaths>
#include <QStringList>
#include <QTextStream>
#include <QVector>

#include <algorithm>

namespace {
constexpr int kMaxEntries = 512;
constexpr int kMaxExecLength = 512;
constexpr int kMaxPinned = 12;
constexpr int kMaxIdLength = 128;

// Categorias canonicas del menu ORION. El orden de esta tabla es la prioridad:
// una entrada con Categories=Utility;TextEditor;Development cae en Desarrollo.
struct CategoryDef {
    const char *xdg;
    const char *id;
    const char *label;
};

const CategoryDef kCategories[] = {
    {"Development", "desarrollo", "Desarrollo"},
    {"Graphics", "graficos", "Gráficos"},
    {"Network", "internet", "Internet"},
    {"AudioVideo", "multimedia", "Multimedia"},
    {"Office", "oficina", "Oficina"},
    {"System", "sistema", "Sistema"},
    {"Settings", "ajustes", "Ajustes"},
    {"Utility", "utilidades", "Utilidades"},
    {"Game", "juegos", "Juegos"},
    {"Education", "educacion", "Educación"},
};

// Techo del puntaje difuso: queda siempre por debajo del nivel mas bajo del
// ranking exacto (comentario = 20), asi un match difuso nunca adelanta a uno
// literal. Ver AppLauncher::searchEntries.
constexpr int kFuzzyCeiling = 19;
constexpr int kFuzzyMinNeedle = 3;
constexpr int kFuzzyMaxNeedle = 32;

// Acciones del sistema. NO salen de un .desktop y NUNCA se ejecutan por un
// Exec: cada una declara un verbo que el QML resuelve contra el camino real
// del shell (SessionManager / LockManager), el mismo que usa el menu de
// sesion. Se declaran con el nombre que se muestra y sinonimos sin tilde,
// para que "cerrar sesion" o "apagar" lleguen a la accion y no a una app.
struct SystemActionDef {
    const char *id;       // id estable, con prefijo para no chocar con un .desktop
    const char *name;     // lo que se muestra y por donde entra el ranking
    const char *keywords; // sinonimos (sin tilde: el plegado ya empareja)
    const char *comment;
    const char *action;   // verbo que el QML resuelve al camino real
    bool requiresLock;    // depende de LockManager.available
};

// El orden importa: a igual puntaje gana la primera (stable_sort). "reiniciar"
// es prefijo de dos acciones y el usuario espera el equipo, no el shell.
const SystemActionDef kSystemActions[] = {
    {"accion:bloquear", "Bloquear la pantalla",
     "bloquear bloqueo pantalla lock lockscreen",
     "Bloquea la sesion y pide la contrasena", "lock", true},
    {"accion:cerrar-sesion", "Cerrar sesión",
     "cerrar sesion salir logout",
     "Termina la sesion del usuario via logind", "logout", false},
    {"accion:reiniciar", "Reiniciar el sistema",
     "reiniciar reinicio reboot restart",
     "Reinicia el equipo via systemd", "reboot", false},
    {"accion:reiniciar-shell", "Reiniciar el shell",
     "reiniciar shell restart reiniciar-shell",
     "Reinicia solo orion-shell sin cerrar la sesion", "restart-shell", false},
    {"accion:apagar", "Apagar el sistema",
     "apagar apagado shutdown poweroff",
     "Apaga el equipo via systemd", "poweroff", false},
};

constexpr int kSystemActionCount = int(sizeof(kSystemActions) / sizeof(kSystemActions[0]));

// --- Transliteracion de acentos de la busqueda -----------------------------
//
// Criterio explicito (documentado en docs/roadmap/DESKTOP-MVP-STATUS.md §4):
//   * Se pliegan a su letra base los acentos vocales y la DIERESIS
//     (á à â ä ã å -> a, é è ê ë -> e, í ì î ï -> i, ó ò ô ö õ -> o,
//      ú ù û ü -> u) y la cedilla (ç -> c). Asi "camara" encuentra "Cámara",
//     "configuracion" -> "Configuración" y "musica" -> "Música".
//   * La ENIE NO se pliega: en espanol es una letra propia, no una "n con
//     tilde". "munoz" no obtiene match literal contra "Muñoz"; solo puede
//     llegar por el nivel difuso (que tolera un error de tipeo).
//   * La tabla es cerrada y explicita en vez de una descomposicion NFKD: el
//     criterio se lee en el codigo y no depende de la base Unicode del sistema.
//   * El plegado es SIMETRICO: se aplica igual a la consulta y a los campos
//     comparados, asi el match funciona en los dos sentidos (con y sin tilde).
QChar foldChar(QChar ch)
{
    switch (ch.unicode()) {
    case 0x00E1:
    case 0x00C1: // á Á
    case 0x00E0:
    case 0x00C0: // à À
    case 0x00E2:
    case 0x00C2: // â Â
    case 0x00E4:
    case 0x00C4: // ä Ä
    case 0x00E3:
    case 0x00C3: // ã Ã
    case 0x00E5:
    case 0x00C5: // å Å
    case 0x0101:
    case 0x0100: // ā Ā
        return QLatin1Char('a');
    case 0x00E9:
    case 0x00C9: // é É
    case 0x00E8:
    case 0x00C8: // è È
    case 0x00EA:
    case 0x00CA: // ê Ê
    case 0x00EB:
    case 0x00CB: // ë Ë
    case 0x0113:
    case 0x0112: // ē Ē
        return QLatin1Char('e');
    case 0x00ED:
    case 0x00CD: // í Í
    case 0x00EC:
    case 0x00CC: // ì Ì
    case 0x00EE:
    case 0x00CE: // î Î
    case 0x00EF:
    case 0x00CF: // ï Ï
    case 0x012B:
    case 0x012A: // ī Ī
        return QLatin1Char('i');
    case 0x00F3:
    case 0x00D3: // ó Ó
    case 0x00F2:
    case 0x00D2: // ò Ò
    case 0x00F4:
    case 0x00D4: // ô Ô
    case 0x00F6:
    case 0x00D6: // ö Ö
    case 0x00F5:
    case 0x00D5: // õ Õ
    case 0x014D:
    case 0x014C: // ō Ō
        return QLatin1Char('o');
    case 0x00FA:
    case 0x00DA: // ú Ú
    case 0x00F9:
    case 0x00D9: // ù Ù
    case 0x00FB:
    case 0x00DB: // û Û
    case 0x00FC:
    case 0x00DC: // ü Ü (dieresis: misma letra base)
    case 0x016B:
    case 0x016A: // ū Ū
        return QLatin1Char('u');
    case 0x00E7:
    case 0x00C7: // ç Ç
        return QLatin1Char('c');
    case 0x00FD:
    case 0x00DD: // ý Ý
    case 0x00FF:
    case 0x0178: // ÿ Ÿ
        return QLatin1Char('y');
    case 0x00F1:
    case 0x00D1: // ñ Ñ (letra propia: se queda como enie)
        return QChar(0x00F1);
    default:
        return ch;
    }
}

// Plegado de mayusculas + acentos. Con el mismo criterio a ambos lados de la
// comparacion, "camara" y "Cámara" caen en la misma clave.
QString foldForSearch(const QString &text)
{
    QString folded;
    folded.reserve(text.size());
    for (const QChar ch : text) {
        const ushort code = ch.unicode();
        // Diacritico combinante suelto (un .desktop en NFD): sobre una 'n' es
        // la enie; sobre cualquier otra letra ya cumplio su funcion.
        if (code >= 0x0300 && code <= 0x036F) {
            if (code == 0x0303 && folded.endsWith(QLatin1Char('n')))
                folded[folded.size() - 1] = QChar(0x00F1);
            continue;
        }
        folded.append(foldChar(ch).toCaseFolded());
    }
    return folded;
}

// Distancia de Levenshtein acotada: devuelve maxDistance + 1 apenas sabe que la
// distancia supera el tope (corte por fila y por diferencia de longitudes), asi
// comparar la consulta contra cientos de tokens no cuesta.
int boundedDistance(const QString &a, const QString &b, int maxDistance)
{
    const int n = a.size();
    const int m = b.size();
    if (n - m > maxDistance || m - n > maxDistance)
        return maxDistance + 1;

    QVector<int> prev(m + 1);
    QVector<int> cur(m + 1);
    for (int j = 0; j <= m; ++j)
        prev[j] = j;

    for (int i = 1; i <= n; ++i) {
        cur[0] = i;
        int rowBest = cur[0];
        const QChar ca = a.at(i - 1).toCaseFolded();
        for (int j = 1; j <= m; ++j) {
            const int cost = (ca == b.at(j - 1).toCaseFolded()) ? 0 : 1;
            int value = prev[j] + 1;
            if (cur[j - 1] + 1 < value)
                value = cur[j - 1] + 1;
            if (prev[j - 1] + cost < value)
                value = prev[j - 1] + cost;
            cur[j] = value;
            if (value < rowBest)
                rowBest = value;
        }
        if (rowBest > maxDistance)
            return maxDistance + 1;
        prev.swap(cur);
    }
    return prev[m] > maxDistance ? maxDistance + 1 : prev[m];
}

// True si `needle` aparece como subsecuencia de `text` ocupando un tramo
// acotado: cubre letras salteadas o faltantes sin aceptar coincidencias
// desperdigadas por todo el nombre.
bool isLooseSubsequence(const QString &needle, const QString &text)
{
    const int budget = qMax(needle.size() * 2, needle.size() + 3);
    int from = 0;
    int first = -1;
    int last = -1;
    for (const QChar ch : needle) {
        const int found = text.indexOf(ch, from, Qt::CaseInsensitive);
        if (found < 0)
            return false;
        if (first < 0)
            first = found;
        last = found;
        from = found + 1;
    }
    return (last - first + 1) <= budget;
}

// Puntaje difuso (0 = sin coincidencia). Se calcula SOLO cuando la consulta no
// cae en ninguno de los niveles literales, y nunca alcanza kFuzzyCeiling.
int fuzzyScore(const QString &needle, const QString &name, const QString &keywords,
               const QString &id, const QString &comment)
{
    const int len = needle.size();
    if (len < kFuzzyMinNeedle || len > kFuzzyMaxNeedle)
        return 0;

    // Mismo criterio de normalizacion que los niveles literales: acentos y
    // dieresis plegados a la letra base, enie preservada. La distancia de
    // Levenshtein se mide sobre el texto plegado.
    const QString foldedNeedle = foldForSearch(needle);
    const QString foldedName = foldForSearch(name);
    const QString foldedKeywords = foldForSearch(keywords);
    const QString foldedId = foldForSearch(id);
    const QString foldedComment = foldForSearch(comment);

    // Tolerancia proporcional: una consulta corta no admite dos erres.
    const int queryTolerance = len <= 4 ? 1 : (len <= 7 ? 2 : 3);
    static const QRegularExpression separators(QStringLiteral("[^\\p{L}\\p{N}+]+"));
    const QStringList needleTokens = foldedNeedle.split(separators, Qt::SkipEmptyParts);
    if (needleTokens.isEmpty())
        return 0;

    // La tolerancia de cada palabra se acota por su PROPIO largo (y por el del
    // token comparado): con la consulta entera, una palabra de 3 letras dentro
    // de una frase larga aceptaria cualquier token de 3 y no discriminaria nada.
    auto toleranceFor = [](int size) {
        return size <= 4 ? 1 : (size <= 7 ? 2 : 3);
    };

    struct Field {
        const QString *text;
        int base;      // puntaje con un solo error de tipeo
        int step;      // cuanto baja por error adicional
        int subseq;    // puntaje si aparece como subsecuencia compacta
    };
    const Field fields[] = {
        {&foldedName, 15, 3, 6},
        {&foldedKeywords, 13, 3, 5},
        {&foldedId, 11, 3, 4},
        {&foldedComment, 8, 2, 3},
    };

    int best = 0;
    for (const Field &field : fields) {
        if (field.text->isEmpty())
            continue;

        // Cada palabra de la consulta debe encontrar su token mas parecido.
        const QStringList tokens = field.text->split(separators, Qt::SkipEmptyParts);
        int totalDistance = 0;
        bool matched = true;
        for (const QString &needleToken : needleTokens) {
            int bestDistance = queryTolerance + 1;
            for (const QString &token : tokens) {
                const int tolerated =
                    qMin(queryTolerance, toleranceFor(qMin(needleToken.size(), token.size())));
                const int distance = boundedDistance(needleToken, token, tolerated);
                // El centinela de boundedDistance (tolerated + 1) puede ser menor
                // que queryTolerance: solo cuenta si respeta SU tolerancia.
                if (distance <= tolerated && distance < bestDistance)
                    bestDistance = distance;
            }
            // Un token de 1-2 letras solo vale exacto: evita falsos positivos.
            if (needleToken.size() < 3 && bestDistance > 0) {
                matched = false;
                break;
            }
            if (bestDistance > queryTolerance) {
                matched = false;
                break;
            }
            totalDistance += bestDistance;
        }

        if (matched) {
            int value = field.base - (totalDistance - 1) * field.step;
            if (value < 1)
                value = 1;
            if (value > best)
                best = value;
        }

        // La subsecuencia solo tiene sentido con una consulta de una palabra:
        // con varias, ya se exige que cada una encuentre su token.
        if (needleTokens.size() == 1 && best < field.subseq
            && isLooseSubsequence(foldedNeedle, *field.text))
            best = field.subseq;
    }

    if (best > kFuzzyCeiling)
        best = kFuzzyCeiling;
    return best;
}
} // namespace

namespace {

// Niveles literales del ranking, compartidos por apps y acciones del sistema:
// exacto 100 > prefijo 80 > contiene 60 > Keywords 40 > id 30 > comentario 20.
// Devuelve 0 si no hay coincidencia literal; el difuso es decision del llamador
// porque necesita los cuatro campos por separado.
int literalScore(const QString &foldedName, const QString &needle,
                 const QString &foldedKeywords, const QString &foldedId,
                 const QString &foldedComment)
{
    if (needle.isEmpty())
        return 1;
    if (foldedName == needle)
        return 100;
    if (foldedName.startsWith(needle))
        return 80;
    if (foldedName.contains(needle))
        return 60;
    if (foldedKeywords.contains(needle))
        return 40;
    if (foldedId.contains(needle))
        return 30;
    if (foldedComment.contains(needle))
        return 20;
    return 0;
}

// Puntaje completo de un candidato: literal, y solo si no hay literal, difuso
// con techo. `bonus` (favorito) se aplica igual que siempre: sin poder cruzar
// el nivel literal mas bajo, y con techo si el match fue difuso.
int rankScore(const QString &needle, const QString &name, const QString &keywords,
              const QString &id, const QString &comment, bool bonus)
{
    const int literal = literalScore(foldForSearch(name), needle,
                                     foldForSearch(keywords), foldForSearch(id),
                                     foldForSearch(comment));
    if (literal > 0)
        return bonus && !needle.isEmpty() ? literal + 5 : literal;
    if (needle.isEmpty())
        return 1;
    int fuzzy = fuzzyScore(needle, name, keywords, id, comment);
    if (fuzzy <= 0)
        return 0;
    if (bonus)
        fuzzy = qMin(fuzzy + 5, kFuzzyCeiling);
    return fuzzy;
}

} // namespace

AppLauncher::AppLauncher(QObject *parent)
    : QAbstractListModel(parent)
{
    QStringList dirs = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
    if (dirs.isEmpty())
        dirs << QStringLiteral("/usr/share/applications");

    for (const QString &dir : dirs) {
        const QString clean = QDir::cleanPath(dir);
        if (!m_searchPath.contains(clean))
            m_searchPath << clean;
    }
    refresh();
    loadPinned();
}

int AppLauncher::rowCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;
    return int(m_entries.size());
}

QVariant AppLauncher::data(const QModelIndex &index, int role) const
{
    if (!index.isValid() || index.row() < 0 || index.row() >= m_entries.size())
        return {};

    const Entry &entry = m_entries.at(index.row());
    switch (role) {
    case NameRole:
        return entry.name;
    case CommentRole:
        return entry.comment;
    case IconRole:
        return entry.icon;
    case ExecRole:
        return entry.exec;
    case IdRole:
        return entry.id;
    case CategoryRole:
        return canonicalCategory(entry);
    default:
        return {};;
    }
}

QHash<int, QByteArray> AppLauncher::roleNames() const
{
    return {
        {NameRole, "name"},
        {CommentRole, "comment"},
        {IconRole, "icon"},
        {ExecRole, "exec"},
        {IdRole, "id"},
        {CategoryRole, "category"},
    };
}

void AppLauncher::setScanning(bool value)
{
    if (m_scanning == value)
        return;
    m_scanning = value;
    emit scanningChanged();
}

void AppLauncher::refresh()
{
    setScanning(true);
    beginResetModel();
    m_entries.clear();
    m_allowedExecs.clear();

    for (const QString &dir : m_searchPath)
        scanDirectory(dir);

    endResetModel();
    setScanning(false);
    // La cantidad cambio (posiblemente): el menu muestra el total real.
    emit countChanged();
    // Los favoritos se resuelven contra las entradas cargadas: si cambia el
    // conjunto de .desktop instalados, el dock tambien cambia.
    emit dockEntriesChanged();
}

void AppLauncher::scanDirectory(const QString &path)
{
    QDir dir(path);
    if (!dir.exists())
        return;

    const QStringList filters{QStringLiteral("*.desktop")};
    const QFileInfoList files = dir.entryInfoList(filters, QDir::Files | QDir::Readable);
    for (const QFileInfo &info : files) {
        if (m_entries.size() >= kMaxEntries)
            return;
        const Entry entry = parseDesktopFile(info.absoluteFilePath());
        if (entry.exec.isEmpty() || entry.name.isEmpty())
            continue;
        if (m_allowedExecs.contains(entry.exec)) // deduplicado por Exec
            continue;
        m_allowedExecs.insert(entry.exec, entry.name);
        m_entries.append(entry);
    }
}

// Parser minimo del formato Desktop Entry (grupo [Desktop Entry]).
AppLauncher::Entry AppLauncher::parseDesktopFile(const QString &path)
{
    Entry entry;
    entry.id = QFileInfo(path).completeBaseName();

    QFile file(path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text))
        return {};

    QTextStream stream(&file);
    bool inDesktopEntry = false;
    bool hidden = false;
    QString type;

    while (!stream.atEnd()) {
        const QString line = stream.readLine().trimmed();
        if (line.isEmpty() || line.startsWith(QLatin1Char('#')))
            continue;
        if (line.startsWith(QLatin1Char('['))) {
            inDesktopEntry = (line == QStringLiteral("[Desktop Entry]"));
            continue;
        }
        if (!inDesktopEntry)
            continue;

        const int sep = line.indexOf(QLatin1Char('='));
        if (sep <= 0)
            continue;

        const QString key = line.left(sep).trimmed();
        const QString value = line.mid(sep + 1).trimmed();

        if (key == QStringLiteral("Name"))
            entry.name = value;
        else if (key == QStringLiteral("Comment"))
            entry.comment = value;
        else if (key == QStringLiteral("Icon"))
            entry.icon = value;
        else if (key == QStringLiteral("Exec"))
            entry.exec = sanitizeExec(value);
        else if (key == QStringLiteral("Categories"))
            entry.categories = value;
        else if (key == QStringLiteral("Keywords"))
            entry.keywords = value;
        else if (key == QStringLiteral("StartupWMClass"))
            entry.wmClass = value;
        else if (key == QStringLiteral("Type"))
            type = value;
        else if (key == QStringLiteral("NoDisplay") || key == QStringLiteral("Hidden"))
            hidden = hidden || value.compare(QLatin1String("true"), Qt::CaseInsensitive) == 0;
    }

    if (hidden || (type != QStringLiteral("Application") && !type.isEmpty()))
        entry.exec.clear();

    return entry;
}

// Quita los marcadores %f/%u/%F/%U/%i/%c/%k de la especificacion Desktop Entry.
QString AppLauncher::sanitizeExec(const QString &exec)
{
    QString cleaned;
    cleaned.reserve(exec.size());
    for (int i = 0; i < exec.size(); ++i) {
        const QChar ch = exec.at(i);
        if (ch == QLatin1Char('%') && i + 1 < exec.size()) {
            const QChar code = exec.at(i + 1);
            if (QStringLiteral("fFuUdDnNickvm").contains(code)) {
                ++i;
                continue;
            }
        }
        cleaned.append(ch);
    }
    cleaned = cleaned.simplified();
    if (cleaned.size() > kMaxExecLength)
        return {};
    return cleaned;
}

QStringList AppLauncher::filter(const QString &query) const
{
    // Misma normalizacion que searchEntries(): acentos plegados a ambos lados.
    const QString needle = foldForSearch(query.trimmed());
    QStringList result;
    for (int row = 0; row < m_entries.size(); ++row) {
        const Entry &entry = m_entries.at(row);
        if (needle.isEmpty() || foldForSearch(entry.name).contains(needle)
            || foldForSearch(entry.comment).contains(needle)
            || foldForSearch(entry.id).contains(needle)) {
            result << entry.name;
        }
    }
    return result;
}

QVariantList AppLauncher::searchEntries(const QString &query, const QString &category,
                                        int limit) const
{
    // Normalizacion simetrica: se pliega la consulta UNA vez y cada campo una
    // vez por entrada, asi "camara" y "Cámara" comparan sobre la misma clave.
    // Todos los niveles (literal, keywords, id, comentario y difuso) usan las
    // versiones plegadas; los resultados devuelven el texto ORIGINAL.
    const QString needle = foldForSearch(query.trimmed());
    const QString wanted = category.trimmed().toLower();
    const bool filterCategory = !wanted.isEmpty() && wanted != QStringLiteral("todos");

    // Relevancia: exacto > prefijo > contiene > palabra clave > id > comentario
    // y, solo si ninguno de esos niveles coincide, difuso (<= kFuzzyCeiling).
    // Un favorito suma 5 para que quede por encima de un empate.
    //
    // Las ACCIONES DEL SISTEMA compiten con las apps con el MISMO campo de
    // puntaje (`rankScore`): no hay una tabla de ranking paralela. Lo unico que
    // se acota es el bonus de favorito, que no aplica porque una accion no se
    // puede fijar al dock.
    struct Scored {
        int score;
        int row;    // >= 0: indice en m_entries
        int action; // >= 0: indice en kSystemActions
    };

    QList<Scored> scored;
    for (int row = 0; row < m_entries.size(); ++row) {
        const Entry &entry = m_entries.at(row);
        if (filterCategory && canonicalCategory(entry) != wanted)
            continue;

        const int score = rankScore(needle, entry.name, entry.keywords, entry.id,
                                    entry.comment,
                                    m_pinned.contains(entry.id, Qt::CaseInsensitive));
        if (score <= 0)
            continue;
        scored.append(Scored{score, row, -1});
    }

    // Acciones del sistema: entran en la categoria "sistema" y en "todas", y
    // el filtro por categoria las excluye igual que a una app de otra categoria.
    const QString systemCategory = QStringLiteral("sistema");
    if (!filterCategory || wanted == systemCategory) {
        for (int i = 0; i < kSystemActionCount; ++i) {
            const SystemActionDef &def = kSystemActions[i];
            const int score = rankScore(needle, QString::fromUtf8(def.name),
                                        QString::fromUtf8(def.keywords),
                                        QString::fromLatin1(def.id),
                                        QString::fromUtf8(def.comment), false);
            if (score <= 0)
                continue;
            scored.append(Scored{score, -1, i});
        }
    }

    std::stable_sort(scored.begin(), scored.end(),
                     [](const Scored &a, const Scored &b) {
                         return a.score > b.score;
                     });

    QVariantList result;
    for (const Scored &item : scored) {
        if (result.size() >= limit)
            break;

        if (item.action >= 0) {
            const SystemActionDef &def = kSystemActions[item.action];
            result.append(QVariantMap{
                {QStringLiteral("index"), -1},
                {QStringLiteral("id"), QString::fromLatin1(def.id)},
                {QStringLiteral("name"), QString::fromUtf8(def.name)},
                {QStringLiteral("comment"), QString::fromUtf8(def.comment)},
                {QStringLiteral("icon"), QString()},
                {QStringLiteral("kind"), QStringLiteral("action")},
                {QStringLiteral("action"), QString::fromLatin1(def.action)},
                {QStringLiteral("requiresLock"), def.requiresLock},
                {QStringLiteral("category"), systemCategory},
                {QStringLiteral("categoryLabel"), categoryLabel(systemCategory)},
                {QStringLiteral("pinned"), false},
                {QStringLiteral("score"), item.score},
            });
            continue;
        }

        const Entry &entry = m_entries.at(item.row);
        const QString entryCategory = canonicalCategory(entry);
        result.append(QVariantMap{
            {QStringLiteral("index"), item.row},
            {QStringLiteral("id"), entry.id},
            {QStringLiteral("name"), entry.name},
            {QStringLiteral("comment"), entry.comment},
            {QStringLiteral("icon"), entry.icon},
            {QStringLiteral("kind"), QStringLiteral("app")},
            {QStringLiteral("action"), QString()},
            {QStringLiteral("requiresLock"), false},
            {QStringLiteral("category"), entryCategory},
            {QStringLiteral("categoryLabel"), categoryLabel(entryCategory)},
            {QStringLiteral("pinned"), m_pinned.contains(entry.id, Qt::CaseInsensitive)},
            {QStringLiteral("score"), item.score},
        });
    }
    return result;
}

QString AppLauncher::canonicalCategory(const Entry &entry)
{
    if (entry.categories.isEmpty())
        return QStringLiteral("otras");

    const QStringList tokens =
        entry.categories.split(QLatin1Char(';'), Qt::SkipEmptyParts);
    for (const CategoryDef &def : kCategories) {
        for (const QString &token : tokens) {
            if (token.compare(QLatin1String(def.xdg), Qt::CaseInsensitive) == 0)
                return QString::fromLatin1(def.id);
        }
    }
    return QStringLiteral("otras");
}

QString AppLauncher::categoryLabel(const QString &id)
{
    for (const CategoryDef &def : kCategories) {
        if (id == QLatin1String(def.id))
            return QString::fromUtf8(def.label);
    }
    return QStringLiteral("Otras");
}

QVariantList AppLauncher::categories() const
{
    QHash<QString, int> counts;
    for (const Entry &entry : m_entries)
        counts[canonicalCategory(entry)] += 1;
    // Las acciones del sistema son resultados del buscador, asi que el conteo
    // las incluye: "Todas" y "Sistema" son lo que el usuario va a ver de verdad
    // al entrar en ese chip. No se inventa una categoria nueva.
    const QString systemCategory = QStringLiteral("sistema");
    counts[systemCategory] += kSystemActionCount;

    QVariantList result;
    result.append(QVariantMap{{QStringLiteral("id"), QStringLiteral("todos")},
                              {QStringLiteral("label"), QStringLiteral("Todas")},
                              {QStringLiteral("count"), int(m_entries.size()) + kSystemActionCount}});

    for (const CategoryDef &def : kCategories) {
        const QString id = QString::fromLatin1(def.id);
        const int count = counts.value(id);
        if (count <= 0)
            continue;
        result.append(QVariantMap{{QStringLiteral("id"), id},
                                  {QStringLiteral("label"), QString::fromUtf8(def.label)},
                                  {QStringLiteral("count"), count}});
    }

    const int other = counts.value(QStringLiteral("otras"));
    if (other > 0) {
        result.append(QVariantMap{{QStringLiteral("id"), QStringLiteral("otras")},
                                  {QStringLiteral("label"), QStringLiteral("Otras")},
                                  {QStringLiteral("count"), other}});
    }
    return result;
}

QVariantList AppLauncher::favorites() const
{
    QVariantList result;
    // Mismo almacen y misma resolucion que el dock: no se duplica la logica.
    const QVariantList pinned = dockEntries();
    for (const QVariant &value : pinned) {
        QVariantMap item = value.toMap();
        const int row = item.value(QStringLiteral("index")).toInt();
        if (row >= 0 && row < m_entries.size())
            item.insert(QStringLiteral("category"), canonicalCategory(m_entries.at(row)));
        item.insert(QStringLiteral("pinned"), true);
        result.append(item);
    }
    return result;
}

bool AppLauncher::togglePin(const QString &id)
{
    return isPinned(id) ? unpinFromDock(id) : pinToDock(id);
}

// --- Dock: favoritos fijados ------------------------------------------------

QString AppLauncher::dockConfigPath()
{
    const QString dir = QStandardPaths::writableLocation(QStandardPaths::AppConfigLocation);
    if (dir.isEmpty())
        return {};
    QDir().mkpath(dir);
    return dir + QStringLiteral("/dock.json");
}

int AppLauncher::rowForId(const QString &id) const
{
    if (id.isEmpty() || id.size() > kMaxIdLength)
        return -1;
    for (int row = 0; row < m_entries.size(); ++row) {
        if (m_entries.at(row).id.compare(id, Qt::CaseInsensitive) == 0)
            return row;
    }
    return -1;
}

void AppLauncher::loadPinned()
{
    m_pinned.clear();

    const QString path = dockConfigPath();
    QFile file(path);
    if (path.isEmpty() || !file.open(QIODevice::ReadOnly)) {
        // Sin configuracion: se fija un conjunto de referencia que exista en el
        // sistema. Nunca se vuelca el catalogo entero al dock.
        const QStringList candidates{
            QStringLiteral("org.kde.konsole"), QStringLiteral("konsole"),
            QStringLiteral("org.gnome.Terminal"), QStringLiteral("xterm"),
            QStringLiteral("org.kde.dolphin"), QStringLiteral("dolphin"),
            QStringLiteral("org.gnome.Nautilus"), QStringLiteral("systemsettings"),
            QStringLiteral("org.kde.systemsettings"), QStringLiteral("kate"),
            QStringLiteral("org.gnome.TextEditor"), QStringLiteral("firefox"),
        };
        for (const QString &candidate : candidates) {
            if (m_pinned.size() >= kMaxPinned)
                break;
            if (rowForId(candidate) >= 0)
                m_pinned << candidate;
        }
        return;
    }

    const QJsonObject root = QJsonDocument::fromJson(file.readAll()).object();
    const QJsonArray pinned = root.value(QStringLiteral("pinned")).toArray();
    for (const QJsonValue &value : pinned) {
        const QString id = value.toString().trimmed();
        if (id.isEmpty() || id.size() > kMaxIdLength || m_pinned.size() >= kMaxPinned)
            continue;
        if (!m_pinned.contains(id, Qt::CaseInsensitive))
            m_pinned << id;
    }
}

bool AppLauncher::savePinned() const
{
    const QString path = dockConfigPath();
    if (path.isEmpty())
        return false;

    QJsonArray pinned;
    for (const QString &id : m_pinned)
        pinned.append(id);
    const QJsonObject root{{QStringLiteral("version"), 1},
                           {QStringLiteral("pinned"), pinned}};

    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly))
        return false;
    file.write(QJsonDocument(root).toJson(QJsonDocument::Indented));
    return file.commit();
}

namespace {
// Candidatos de app_id de una entrada .desktop: el nombre de archivo
// (org.kde.dolphin) y el StartupWMClass (dolphin) pueden no coincidir con el
// app_id que publica el compositor; appIdMatches() tolera las dos formas.
QStringList candidatesFor(const QString &id, const QString &wmClass)
{
    QStringList candidates;
    const QStringList source = {wmClass, id};
    for (const QString &raw : source) {
        QString value = raw.trimmed().toLower();
        if (value.endsWith(QLatin1String(".desktop")))
            value.chop(8);
        if (value.isEmpty() || candidates.contains(value))
            continue;
        candidates.append(value);
    }
    return candidates;
}
} // namespace

QVariantList AppLauncher::dockEntries() const
{
    QVariantList result;
    for (const QString &id : m_pinned) {
        const int row = rowForId(id);
        if (row < 0)
            continue; // fijado pero ya no instalado: no se inventa el item
        const Entry &entry = m_entries.at(row);
        result.append(QVariantMap{
            {QStringLiteral("index"), row},
            {QStringLiteral("id"), entry.id},
            {QStringLiteral("name"), entry.name},
            {QStringLiteral("icon"), entry.icon},
            {QStringLiteral("exec"), entry.exec},
            {QStringLiteral("appIds"), candidatesFor(entry.id, entry.wmClass)},
        });
    }
    return result;
}

QStringList AppLauncher::pinnedAppIds() const
{
    QStringList result;
    const QVariantList entries = dockEntries();
    for (const QVariant &value : entries) {
        const QStringList candidates =
            value.toMap().value(QStringLiteral("appIds")).toStringList();
        for (const QString &candidate : candidates) {
            if (!result.contains(candidate))
                result.append(candidate);
        }
    }
    return result;
}

bool AppLauncher::pinToDock(const QString &id)
{
    if (rowForId(id) < 0)
        return false; // solo entradas reales del sistema
    if (m_pinned.contains(id, Qt::CaseInsensitive) || m_pinned.size() >= kMaxPinned)
        return false;
    m_pinned << m_entries.at(rowForId(id)).id;
    savePinned();
    emit dockEntriesChanged();
    return true;
}

bool AppLauncher::unpinFromDock(const QString &id)
{
    for (int i = 0; i < m_pinned.size(); ++i) {
        if (m_pinned.at(i).compare(id, Qt::CaseInsensitive) == 0) {
            m_pinned.removeAt(i);
            savePinned();
            emit dockEntriesChanged();
            return true;
        }
    }
    return false;
}

bool AppLauncher::isPinned(const QString &id) const
{
    return m_pinned.contains(id, Qt::CaseInsensitive);
}

bool AppLauncher::launch(int row)
{
    if (row < 0 || row >= m_entries.size()) {
        emit launchFailed(QString(), QStringLiteral("entrada inexistente"));
        return false;
    }
    return launchExec(m_entries.at(row).exec);
}

bool AppLauncher::launchExec(const QString &exec)
{
    if (exec.isEmpty()) {
        emit launchFailed(exec, QStringLiteral("Exec vacio"));
        return false;
    }
    // Solo se permiten Execs que el modelo haya cargado de un .desktop real.
    if (!m_allowedExecs.contains(exec)) {
        emit launchFailed(exec, QStringLiteral("Exec no autorizado por el modelo"));
        return false;
    }

    QStringList args = QProcess::splitCommand(exec);
    if (args.isEmpty()) {
        emit launchFailed(exec, QStringLiteral("Exec no parseable"));
        return false;
    }

    const QString program = args.takeFirst();
    QProcess process;
    process.setProgram(program);
    process.setArguments(args);
    process.setWorkingDirectory(QDir::homePath());
    if (!process.startDetached()) {
        emit launchFailed(exec, QStringLiteral("no se pudo iniciar el proceso"));
        return false;
    }
    return true;
}
