#pragma once

#include <QObject>
#include <QProcess>
#include <QTemporaryDir>
#include <QVariantList>

class Backend final : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QVariantList layouts READ layouts NOTIFY layoutsChanged)
    Q_PROPERTY(bool busy READ busy NOTIFY busyChanged)
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)

public:
    explicit Backend(QObject *parent = nullptr);
    QVariantList layouts() const { return m_layouts; }
    bool busy() const { return m_busy; }
    QString error() const;
    const QString &worker() const { return m_worker; }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void prepareCapture();
    Q_INVOKABLE void capture(const QString &name, int desktop);
    Q_INVOKABLE void apply(const QString &id, int desktop);

signals:
    void layoutsChanged();
    void busyChanged();
    void errorChanged();
    void captureReady(int desktop);
    void captureFinished(bool success);
    void applied();

private:
    void run(const QString &action, const QStringList &arguments);
    void finish(bool success, const QByteArray &message = {}, const QStringList &arguments = {});

    QTemporaryDir m_directory;
    QProcess m_process;
    QString m_worker;
    QString m_action;
    QByteArray m_errorMessage;
    QStringList m_errorArguments;
    QVariantList m_layouts;
    bool m_busy = false;
};
