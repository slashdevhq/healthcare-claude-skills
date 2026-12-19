-- Local development only.
INSERT INTO patients (id, name, dob, phone, email) VALUES
  (1, 'Demo Patient Four', '1975-01-01', '555-0104', 'demo.four@example.com'),
  (2, 'Ottoline Brackenshaw', '1966-03-12', '919-555-0382', 'ottoline@harborpoint.internal');

INSERT INTO notes (patient_id, body) VALUES
  (1, 'Demo note. Follow up in two weeks.'),
  (2, 'Ottoline called from her sister''s house on Pine Hollow Road about the new inhaler.');
