from dataclasses import dataclass

@dataclass
class Prompt:

    def __init__(self, prompt: str):
        self.prompt = prompt
    
    def format(self, **kwargs) -> str:
        return self.prompt.format(**kwargs)

    @classmethod
    def load(cls, prompt_path: str) -> "Prompt":
        prompt = ""
        with open(prompt_path, "r") as f:
            prompt = f.read()
        return cls(prompt)
