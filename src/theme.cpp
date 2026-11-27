#include "theme.h"

#include <QFile>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocale>
#include <QProcess>
#include <QRegularExpression>
#include <QStandardPaths>
#include <QTimer>
#include <QVariantMap>
#include <cmath>

namespace {
QByteArray readFile(const QString &path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray{};
}
}

Theme::Theme(QObject *parent) : QObject(parent)
{
    reload();
    auto timer = new QTimer(this);
    connect(timer, &QTimer::timeout, this, &Theme::reload);
    timer->start(1000);

    if (!qEnvironmentVariableIsEmpty("HYPRLAND_INSTANCE_SIGNATURE") &&
            QGuiApplication::platformName().startsWith("wayland")) {
        auto process = new QProcess(this);
        connect(process, &QProcess::finished, this, [this, process] {
            const auto data = QJsonDocument::fromJson(process->readAllStandardOutput()).object();
            const int radius = qMax(0, data.value("int").toInt());
            if (radius != m_radius) {
                m_radius = radius;
                emit changed();
            }
            process->deleteLater();
        });
        connect(process, &QProcess::errorOccurred, process, &QObject::deleteLater);
        process->start("hyprctl", {"-j", "getoption", "decoration:rounding"});
    }
}

void Theme::reload()
{
    const auto state = QStandardPaths::writableLocation(QStandardPaths::GenericStateLocation);
    const auto data = QString::fromUtf8(readFile(state + "/omarchy/current/theme/colors.toml"));
    const auto color = [&data](const QString &key, const QColor &fallback) {
        const QRegularExpression pattern("(?m)^\\s*" + key + R"re(\s*=\s*["'](#[0-9a-fA-F]{6})["'])re");
        const QColor found(pattern.match(data).captured(1));
        return found.isValid() ? found : fallback;
    };
    const auto background = color("background", "#202020");
    const bool dark = background.lightnessF() < 0.5;
    const QList<QColor> colors{
        background, color("foreground", dark ? "#eeeeee" : "#181818"),
        color("accent", dark ? "#ffd60a" : "#825c00"),
        color("muted", dark ? "#a7a7a7" : "#555555"),
        color("dark_background", dark ? background.darker(117) : background.darker(104)),
        color("selection_background", dark ? "#414141" : "#d4d4d4"),
    };
    if (m_colors != colors) {
        m_colors = colors;
        emit changed();
    }
}

QColor Theme::accentForeground() const
{
    const auto linear = [](double channel) {
        return channel <= 0.04045 ? channel / 12.92 : std::pow((channel + 0.055) / 1.055, 2.4);
    };
    const auto color = accent();
    const double luminance = 0.2126 * linear(color.redF()) + 0.7152 * linear(color.greenF())
                             + 0.0722 * linear(color.blueF());
    return luminance > 0.179 ? Qt::black : Qt::white;
}

Translator::Translator(QObject *parent) : QTranslator(parent)
{
    reload();
    auto timer = new QTimer(this);
    connect(timer, &QTimer::timeout, this, &Translator::reload);
    timer->start(1000);
}

void Translator::reload()
{
    const auto config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
    QString language = QString::fromUtf8(readFile(config + "/omarchy/language")).trimmed();
    if (language.isEmpty())
        language = QLocale::system().bcp47Name();
    language.replace('_', '-');
    if (language == m_language)
        return;

    m_language = language;
    QLocale locale(language);
    QLocale::setDefault(locale);
    QGuiApplication::setLayoutDirection(locale.textDirection());
    const auto code = language.section('-', 0, 0).toLower();
    m_catalog = QJsonDocument::fromJson(readFile(":/i18n/" + code + ".json")).object().toVariantMap();
    emit changed();
}

QString Translator::translate(const char *, const char *sourceText, const char *, int count) const
{
    const auto value = m_catalog.value(QString::fromUtf8(sourceText));
    if (value.typeId() == QMetaType::QVariantList)
        return value.toList().value(count == 1 ? 0 : 1).toString();
    return value.toString();
}
