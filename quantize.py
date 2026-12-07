import os

# Turn off an optional speed-up feature that does not work on Windows
os.environ["USE_HUB_KERNELS"] = "NO"

from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, pipeline

model_folder = "downloaded_model"
quantized_folder = "quantized_model"

print("Loading and quantizing model to 4-bit...")
config = BitsAndBytesConfig(load_in_4bit=True)
tokenizer = AutoTokenizer.from_pretrained(model_folder)
model = AutoModelForCausalLM.from_pretrained(model_folder, quantization_config=config)

print("Saving quantized model...")
model.save_pretrained(quantized_folder)
tokenizer.save_pretrained(quantized_folder)

print("Loading quantized model...")
chat = pipeline("text-generation", model=quantized_folder)

question = input("Ask something: ")

messages = [{"role": "user", "content": question}]

result = chat(messages, max_new_tokens=200)

answer = result[0]["generated_text"][-1]["content"]

print("Answer:", answer)
