#include "backend.h"

#include <QCoreApplication>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QUrl>

namespace {
QVariantMap layoutItem(const QJsonObject &object)
{
    auto item = object.toVariantMap();
    item["preview"] = QUrl::fromLocalFile(item["preview"].toString());
    return item;
}
}

Backend::Backend(QObject *parent) : QObject(parent)
{
    if (m_directory.isValid()) {
        const auto workerPath = m_directory.filePath("layouts.py");
        if (QFile::copy(":/layouts.py", workerPath))
            m_worker = workerPath;
    }

    connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart)
            finish(false, QT_TR_NOOP("Could not start %1."), {m_process.program()});
    });
    connect(&m_process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        const auto output = m_process.readAllStandardOutput();
        const auto error = QString::fromUtf8(m_process.readAllStandardError()).trimmed();
        if (code != 0 || status != QProcess::NormalExit) {
            const auto diagnostic = QJsonDocument::fromJson(error.toUtf8()).object();
            const auto message = diagnostic.value("message").toString();
            if (!message.isEmpty()) {
                QStringList arguments;
                for (const auto &value : diagnostic.value("arguments").toArray())
                    arguments.append(value.toString());
                finish(false, message.toUtf8(), arguments);
            } else if (error.isEmpty()) {
                finish(false, QT_TR_NOOP("The layout operation failed."));
            } else {
                finish(false, QT_TR_NOOP("The layout operation failed. %1"), {error});
            }
            return;
        }
        const auto document = QJsonDocument::fromJson(output);
        if (m_action == "prepare") {
            const int desktop = document.object().value("id").toInt();
            if (desktop <= 0) {
                finish(false, QT_TR_NOOP("Open a regular Hyprland desktop first."));
                return;
            }
            finish(true);
            emit captureReady(desktop);
            return;
        } else if (m_action == "list" && document.isArray()) {
            m_layouts.clear();
            for (const auto &value : document.array())
                m_layouts.append(layoutItem(value.toObject()));
            emit layoutsChanged();
        } else if (m_action == "capture" && document.isObject()) {
            m_layouts.prepend(layoutItem(document.object()));
            emit layoutsChanged();
        } else if (m_action != "apply" || !document.isObject()) {
            finish(false, QT_TR_NOOP("Could not read the layout data."));
            return;
        }
        finish(true);
    });
}

QString Backend::error() const
{
    if (m_errorMessage.isEmpty())
        return {};
    const auto message = QCoreApplication::translate("Backend", m_errorMessage.constData());
    if (m_errorArguments.size() == 2)
        return message.arg(m_errorArguments[0], m_errorArguments[1]);
    if (m_errorArguments.size() == 1)
        return message.arg(m_errorArguments[0]);
    return message;
}

void Backend::refresh()
{
    run("list", {});
}

void Backend::prepareCapture()
{
    run("prepare", {});
}

void Backend::capture(const QString &name, int desktop)
{
    run("capture", {"--desktop", QString::number(desktop), "--", name});
}

void Backend::apply(const QString &id, int desktop)
{
    run("apply", {id, QString::number(desktop)});
}

void Backend::run(const QString &action, const QStringList &arguments)
{
    if (m_busy)
        return;

    m_action = action;
    m_busy = true;
    m_errorMessage.clear();
    m_errorArguments.clear();
    emit busyChanged();
    emit errorChanged();

    if (action == "prepare") {
        m_process.start("hyprctl", {"-j", "activeworkspace"});
        return;
    }

    if (m_worker.isEmpty()) {
        finish(false, QT_TR_NOOP("Could not prepare the layout worker."));
        return;
    }

    m_process.start("python3", QStringList{m_worker, action, "--json", "--gui"} + arguments);
}

void Backend::finish(bool success, const QByteArray &message, const QStringList &arguments)
{
    if (!m_busy)
        return;
    const auto action = m_action;
    m_busy = false;
    m_errorMessage = message;
    m_errorArguments = arguments;
    emit busyChanged();
    emit errorChanged();

    if (action == "capture")
        emit captureFinished(success);
    else if (action == "apply" && success)
        emit applied();
}
