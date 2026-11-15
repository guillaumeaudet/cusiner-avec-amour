-- Export a .pptx to PDF using PowerPoint's own renderer (the one that
-- reproduces the book exactly, unlike LibreOffice).
--
-- usage: osascript export_pdf.applescript /path/book.pptx /path/out.pdf
--
-- Prompts (each once, on first run): "Terminal wants to control
-- Microsoft PowerPoint".
-- PowerPoint stays open afterwards; only the presentation is closed.
-- Uses the standard `save as PDF` export (the "PDF (Printing)" UI variant
-- is not scriptable); prepress fixes color/fonts afterwards.

on run argv
	if (count of argv) is not 2 then
		error "usage: osascript export_pdf.applescript <in.pptx> <out.pdf>"
	end if
	set pptxPath to item 1 of argv
	set pdfPath to item 2 of argv

	tell application "Microsoft PowerPoint"
		activate
		open (POSIX file pptxPath)
		delay 2 -- let the document finish opening before saving
		-- NB: the POSIX file coercion is required — a plain text path
		-- "succeeds" but silently writes nothing.
		save active presentation in (POSIX file pdfPath) as save as PDF
		close active presentation saving no
	end tell

	return pdfPath
end run
