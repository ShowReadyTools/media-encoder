// nlc-host: loads the NotchLC Adobe plugin bundle (RTLD_GLOBAL) and then the driver dylib,
// whose undefined foundation/NotchLC symbols resolve against the plugin.
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <sys/stat.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

static std::string exeDir() {
    char buf[4096];
    uint32_t n = sizeof(buf);
    if (_NSGetExecutablePath(buf, &n) != 0) return ".";
    char real[4096];
    if (!realpath(buf, real)) return ".";
    std::string p(real);
    auto slash = p.find_last_of('/');
    return slash == std::string::npos ? "." : p.substr(0, slash);
}

static bool exists(const std::string& p) {
    struct stat st;
    return stat(p.c_str(), &st) == 0;
}

int main(int argc, char** argv) {
    std::string plugin;
    for (int i = 1; i + 1 < argc; ++i)
        if (strcmp(argv[i], "--plugin") == 0) plugin = argv[i + 1];
    if (plugin.empty()) {
        if (const char* env = getenv("NOTCHLC_PLUGIN")) plugin = env;
    }
    std::string dir = exeDir();
    if (plugin.empty()) {
        const char* candidates[] = {
            "/NotchLCPremierePlugin.bundle/Contents/MacOS/NotchLCPremierePlugin",
            "/../plugin/NotchLCPremierePlugin.bundle/Contents/MacOS/NotchLCPremierePlugin",
            "/../../extracted/NotchLC-1.4.3-macOS-plugin.pkg/Payload/Library/Application Support/Adobe/Common/Plug-ins/7.0/MediaCore/NotchLCPremierePlugin.bundle/Contents/MacOS/NotchLCPremierePlugin",
        };
        for (const char* c : candidates) {
            if (exists(dir + c)) { plugin = dir + c; break; }
        }
        const char* installed = "/Library/Application Support/Adobe/Common/Plug-ins/7.0/MediaCore/NotchLCPremierePlugin.bundle/Contents/MacOS/NotchLCPremierePlugin";
        if (plugin.empty() && exists(installed)) plugin = installed;
    }
    if (plugin.empty() || !exists(plugin)) {
        fprintf(stderr, "nlc-host: NotchLC plugin binary not found. Pass --plugin PATH or set NOTCHLC_PLUGIN.\n");
        return 2;
    }
    // If given the .bundle directory, descend to the Mach-O inside.
    if (plugin.size() > 7 && plugin.compare(plugin.size() - 7, 7, ".bundle") == 0)
        plugin += "/Contents/MacOS/NotchLCPremierePlugin";

    void* ph = dlopen(plugin.c_str(), RTLD_NOW | RTLD_GLOBAL);
    if (!ph) {
        fprintf(stderr, "nlc-host: cannot load plugin %s\n  %s\n", plugin.c_str(), dlerror());
        return 2;
    }
    std::string driver = dir + "/libnlcdriver.dylib";
    void* dh = dlopen(driver.c_str(), RTLD_NOW);
    if (!dh) {
        fprintf(stderr, "nlc-host: cannot load driver %s\n  %s\n", driver.c_str(), dlerror());
        return 2;
    }
    typedef int (*RunFn)(int, char**);
    RunFn run = (RunFn)dlsym(dh, "nlc_run");
    if (!run) {
        fprintf(stderr, "nlc-host: driver has no nlc_run: %s\n", dlerror());
        return 2;
    }
    return run(argc, argv);
}
