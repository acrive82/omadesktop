#include "backend.h"
#include "theme.h"

#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickStyle>
#include <cstdio>

int main(int argc, char **argv)
{
    const QString action = argc > 1 ? QString::fromLocal8Bit(argv[1]) : QString();
    const bool cli = !action.isEmpty() && action != "open";
    if (cli) {
        QCoreApplication app(argc, argv);
        Backend backend;
        if (backend.worker().isEmpty()) {
            std::fputs("Could not prepare the layout worker.\n", stderr);
            return 1;
        }
        QProcess worker;
        worker.setProcessChannelMode(QProcess::ForwardedChannels);
        worker.start("python3", QStringList{backend.worker()} + app.arguments().mid(1));
        if (!worker.waitForStarted() || !worker.waitForFinished(-1)) {
            std::fputs("Could not run the layout worker.\n", stderr);
            return 1;
        }
        return worker.exitStatus() == QProcess::NormalExit ? worker.exitCode() : 1;
    }

    QGuiApplication app(argc, argv);
    app.setApplicationName("omadesktop");
    app.setApplicationVersion("0.1.1");
    app.setDesktopFileName("omadesktop");
    app.setQuitOnLastWindowClosed(false);
    QQuickStyle::setStyle("Material");
    Backend backend;
    Translator translator;
    app.installTranslator(&translator);
    Theme theme;
    QQmlApplicationEngine engine;
    QObject::connect(&translator, &Translator::changed, &engine, &QQmlApplicationEngine::retranslate);
    QObject::connect(&translator, &Translator::changed, &backend, &Backend::errorChanged);
    engine.rootContext()->setContextProperty("backend", &backend);
    engine.rootContext()->setContextProperty("theme", &theme);
    engine.rootContext()->setContextProperty("translator", &translator);
    engine.load(QUrl("qrc:/Main.qml"));
    if (engine.rootObjects().isEmpty())
        return 1;
    return app.exec();
}
