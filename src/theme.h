#pragma once

#include <QColor>
#include <QObject>
#include <QStringList>
#include <QTranslator>
#include <QVariantMap>

class Theme final : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QColor background READ background NOTIFY changed)
    Q_PROPERTY(QColor foreground READ foreground NOTIFY changed)
    Q_PROPERTY(QColor accent READ accent NOTIFY changed)
    Q_PROPERTY(QColor accentForeground READ accentForeground NOTIFY changed)
    Q_PROPERTY(QColor muted READ muted NOTIFY changed)
    Q_PROPERTY(QColor panel READ panel NOTIFY changed)
    Q_PROPERTY(QColor border READ border NOTIFY changed)
    Q_PROPERTY(bool dark READ dark NOTIFY changed)
    Q_PROPERTY(int radius READ radius NOTIFY changed)

public:
    explicit Theme(QObject *parent = nullptr);
    QColor background() const { return m_colors[0]; }
    QColor foreground() const { return m_colors[1]; }
    QColor accent() const { return m_colors[2]; }
    QColor accentForeground() const;
    QColor muted() const { return m_colors[3]; }
    QColor panel() const { return m_colors[4]; }
    QColor border() const { return m_colors[5]; }
    bool dark() const { return background().lightnessF() < 0.5; }
    int radius() const { return m_radius; }

signals:
    void changed();

private:
    void reload();
    QList<QColor> m_colors;
    int m_radius = 0;
};

class Translator final : public QTranslator
{
    Q_OBJECT
    Q_PROPERTY(QString localeName READ localeName NOTIFY changed)

public:
    explicit Translator(QObject *parent = nullptr);
    QString localeName() const { return m_localeName; }
    bool isEmpty() const override { return false; }
    QString translate(const char *context, const char *sourceText,
                      const char *disambiguation, int count) const override;

signals:
    void changed();

private:
    void reload();
    QString m_language;
    QString m_localeName;
    QVariantMap m_catalog;
};
