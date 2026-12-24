export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
export const DIETS = { veg: 'Vegetarian', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Non-vegetarian' }
export const ALLERGENS = { peanut: 'Peanut', tree_nut: 'Tree nuts', dairy: 'Dairy', gluten: 'Gluten', soy: 'Soy', egg: 'Egg', shellfish: 'Shellfish' }
export const allergenName = (a) => ALLERGENS[a] || a

export const EMPTY_PROFILE = { name: '', address: '', city: 'Bengaluru', diet: 'veg', allergens: [], budget: 500 }
