from transformers import pipeline

save_folder = "downloaded_model"

print("Loading model...")
chat = pipeline("text-generation", model=save_folder)

question = input("Ask something: ")

messages = [{"role": "user", "content": question}]

result = chat(messages, max_new_tokens=200)

answer = result[0]["generated_text"][-1]["content"]

print("Answer:", answer)
