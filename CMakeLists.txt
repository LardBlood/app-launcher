cmake_minimum_required(VERSION 3.16)

project(AppLauncher VERSION 1.0 LANGUAGES NONE)

# 1. Locate the Python Interpreter
find_package(Python3 REQUIRED COMPONENTS Interpreter)

# 2. Define the dependency installation as a Build Target
# This will ONLY run when you build this specific target or a target that depends on it.
add_custom_target(install_dependencies
    COMMAND ${Python3_EXECUTABLE} -m pip install PySide6 keyboard
    COMMENT "CI/CD: Installing PySide6 and keyboard dependencies..."
    VERBATIM
)

# 3. Define the Run Target
set(SOURCE_FILE "${CMAKE_CURRENT_SOURCE_DIR}/main.py")

add_custom_target(run
    COMMAND ${Python3_EXECUTABLE} ${SOURCE_FILE}
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    COMMENT "Launching the App Launcher..."
)

# 4. Make 'run' depend on 'install_dependencies'
# This ensures that if you try to run the app, it checks/installs dependencies first.
add_dependencies(run install_dependencies)

# 5. Summary Message
message(STATUS "Build-Time Configuration Ready.")
message(STATUS "Run 'cmake --build . --target run' to install deps and start.")
