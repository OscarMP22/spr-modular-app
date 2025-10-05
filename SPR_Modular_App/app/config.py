from tkinter import messagebox

def read_default_parameters(path="Default_Parameters.txt"):
    parameters = {}
    try:
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                name, value = line.split("=", 1)
                parameters[name.strip()] = value.strip()
    except FileNotFoundError:
        messagebox.showerror("Error", "Default_Parameters file not found.")
    except Exception as e:
        messagebox.showerror("Error", f"Error reading Default_Parameters file: {e}")
    return parameters
