# LifeVault

LifeVault is a local-first document search and question-answering system for personal files.

## Project Description

I often forget filenames and spend time searching through files to find what I need. This became
especially frustrating while gathering university deadlines for master's applications, and led me
to build LifeVault as a way to find information without remembering where I saved it.

I wanted the same approach to work for images, allowing me to search by a scene or visible
content rather than a filename. LifeVault generates searchable image descriptions that may not
be exact but can help surface relevant images, providing a useful starting point when I cannot
remember their filenames. Because my files can contain personal information, I built LifeVault
for my own use with a local-first design, keeping files and processing on my machine by default
rather than relying on an external service.

LifeVault imports files, extracts their contents and indexes them for search. The user can upload
documents, wait for indexing, then search for ranked files or ask a question. Answers use retrieved
passages and include source references; citations should still be checked because they do not
guarantee the model's interpretation is correct.
